import json
from secrets import token_hex, token_urlsafe

from .app import create_app


def main():
    # 用 Flask 测试客户端验证注册、重名校验、登录和退出流程。
    app = create_app({'TESTING': True, 'SECRET_KEY': token_hex(32), 'SESSION_COOKIE_SECURE': True})
    base = 'https://localhost'
    username = 'auth_test_' + token_hex(6)
    password = token_urlsafe(24)

    def expect(response, status, code):
        payload = response.get_json(silent=True) or {}
        if response.status_code != status or payload.get('code') != code:
            raise RuntimeError(f'预期 {status} {code}，收到 {response.status_code} {payload.get("code")}')
        return payload['data']

    with app.test_client() as client:
        csrf = expect(client.get('/api/v1/auth/csrf', base_url=base), 200, 'OK')['csrf_token']
        request = {'username': username, 'password': password}
        signup = {**request, 'confirm_password': password}
        headers = {'X-CSRFToken': csrf}
        user = expect(client.post('/api/v1/auth/register', json=signup, headers=headers, base_url=base), 201, 'OK')
        expect(client.post('/api/v1/auth/register', json=signup, headers=headers, base_url=base), 409, 'USERNAME_CONFLICT')
        expect(client.get('/api/v1/auth/me', base_url=base), 401, 'AUTH_REQUIRED')
        login = expect(client.post('/api/v1/auth/login', json=request, headers=headers, base_url=base), 200, 'OK')
        me = expect(client.get('/api/v1/auth/me', base_url=base), 200, 'OK')
        if user != me or login['user'] != me:
            raise RuntimeError('注册、登录和会话查询返回了不同的用户')
        expect(client.post('/api/v1/auth/logout', headers=headers, base_url=base), 400, 'CSRF_INVALID')
        expect(client.post('/api/v1/auth/logout', headers={'X-CSRFToken': login['csrf_token']}, base_url=base), 200, 'OK')
        expect(client.get('/api/v1/auth/me', base_url=base), 401, 'AUTH_REQUIRED')

    print(json.dumps({'test_user': username, 'user_id': user['id'], 'register': 201, 'duplicate': 409,
                      'login': 200, 'me': 200, 'logout': 200, 'after_logout': 401}, ensure_ascii=False))


if __name__ == '__main__':
    main()
