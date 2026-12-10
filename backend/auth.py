import re
from hmac import compare_digest
from secrets import token_urlsafe
from time import time

import jpype
from flask import Blueprint, current_app, g, jsonify, request, session
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug.exceptions import BadRequest
from werkzeug.security import check_password_hash, generate_password_hash

from . import auth_store


auth = Blueprint('auth', __name__, url_prefix='/api/v1/auth')
USERNAME = re.compile(r'[a-zA-Z0-9_]{3,30}')
SESSION_SECONDS = 8 * 3600
CSRF_SECONDS = 3600
DUMMY_HASH = generate_password_hash(token_urlsafe(32))


def success(data, status=200):
    return jsonify(code='OK', message='ok', data=data), status


def failure(code, message, status, errors=()):
    return jsonify(code=code, message=message, data=None, errors=list(errors)), status


def invalid(field, reason):
    return failure('VALIDATION_ERROR', '参数校验失败', 400, [{'field': field, 'reason': reason}])


def csrf_serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt='wenji-csrf-v1')


def csrf_token():
    # 为当前会话生成签名令牌，前端写请求通过请求头带回。
    nonce = session.get('csrf_nonce')
    if nonce is None:
        nonce = token_urlsafe(32)
        session['csrf_nonce'] = nonce
    return csrf_serializer().dumps(nonce)


def valid_csrf():
    nonce = session.get('csrf_nonce')
    token = request.headers.get('X-CSRFToken', '')
    if not nonce or not token or len(token) > 1024:
        return False
    try:
        sent = csrf_serializer().loads(token, max_age=CSRF_SECONDS)
    except BadData:
        return False
    return isinstance(sent, str) and compare_digest(sent.encode(), nonce.encode())


@auth.after_request
def no_cache(response):
    response.headers['Cache-Control'] = 'no-store'
    return response


def check_session(*, require_login):
    # 从会话读取用户 ID，清理过期会话，并校验写操作的 CSRF 令牌。
    if not current_app.secret_key:
        return failure('INTERNAL_ERROR', '后端会话配置未完成', 500)

    g.user_id = session.get('user_id')
    if g.user_id is not None and session.get('expires_at', 0) <= time():
        session.clear()
        g.user_id = None
    if require_login and g.user_id is None:
        return failure('AUTH_REQUIRED', '请先登录', 401)
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and not valid_csrf():
        return failure('CSRF_INVALID', 'CSRF 令牌无效，请重新获取后重试', 400)


@auth.before_request
def check_request():
    return check_session(require_login=request.endpoint in ('auth.me', 'auth.logout'))


@auth.errorhandler(jpype.JException)
def database_error(error):
    state = getattr(error, 'getSQLState', lambda: None)() or ''
    current_app.logger.error('账号接口 JDBC 调用失败，SQLSTATE=%s', state or 'unknown')
    if state.startswith(('08', '28', '3D')):
        return failure('DB_UNAVAILABLE', '数据库连接不可用', 503)
    return failure('INTERNAL_ERROR', '账号操作失败', 500)


def credentials(*, registration):
    # 统一校验账号请求，注册时额外验证密码长度和确认密码。
    if request.mimetype != 'application/json':
        return None, failure('UNSUPPORTED_MEDIA_TYPE', '请求体必须为 JSON', 415)
    try:
        body = request.get_json()
    except BadRequest:
        return None, failure('INVALID_JSON', 'JSON 格式错误', 400)
    if not isinstance(body, dict):
        return None, invalid('', '请求体必须是 JSON 对象')

    fields = {'username', 'password', 'confirm_password'} if registration else {'username', 'password'}
    extra = body.keys() - fields
    if extra:
        return None, invalid(sorted(extra)[0], '未约定的字段')
    username = body.get('username')
    if not isinstance(username, str) or not USERNAME.fullmatch(username.strip()):
        return None, invalid('username', '用户名须为 3 到 30 位字母、数字或下划线')
    password = body.get('password')
    lower = 8 if registration else 1
    if not isinstance(password, str) or not lower <= len(password) <= 128:
        return None, invalid('password', f'密码须为 {lower} 到 128 个字符')
    try:
        password.encode('utf-8')
    except UnicodeEncodeError:
        return None, invalid('password', '密码包含无效字符')
    if registration and not password.strip():
        return None, invalid('password', '密码须包含非空白字符')
    if registration and body.get('confirm_password') != password:
        return None, invalid('confirm_password', '两次输入的密码不一致')
    return (username.strip().lower(), password), None


@auth.get('/csrf')
def csrf():
    return success({'csrf_token': csrf_token()})


@auth.post('/register')
def register():
    # 先对密码做哈希，再交给数据层创建账号。
    values, error = credentials(registration=True)
    if error:
        return error
    username, password = values
    try:
        user = auth_store.register_user(username, generate_password_hash(password))
    except auth_store.UsernameConflict:
        return failure('USERNAME_CONFLICT', '用户名已被使用', 409)
    return success(user, 201)


@auth.post('/login')
def login():
    # 核对密码哈希，登录成功后建立新会话。
    values, error = credentials(registration=False)
    if error:
        return error
    username, password = values
    account = auth_store.find_login_user(username)
    matches = check_password_hash(account[1] if account else DUMMY_HASH, password)
    if not account or not matches:
        return failure('LOGIN_FAILED', '用户名或密码不正确', 401)

    user = account[0]
    session.clear()
    session.permanent = True
    session['user_id'] = user['id']
    session['expires_at'] = int(time()) + SESSION_SECONDS
    return success({'user': user, 'csrf_token': csrf_token()})


@auth.get('/me')
def me():
    user = auth_store.get_user(g.user_id)
    if user is None:
        session.clear()
        return failure('AUTH_REQUIRED', '请先登录', 401)
    return success(user)


@auth.post('/logout')
def logout():
    session.clear()
    return success({'csrf_token': csrf_token()})
