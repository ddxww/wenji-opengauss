import re
from datetime import datetime

import jpype
from flask import Blueprint, current_app, g, request
from werkzeug.exceptions import BadRequest

from . import generation_store, prompt_store, stats_store
from .auth import check_session, failure, invalid, no_cache, success


prompts = Blueprint('prompts', __name__, url_prefix='/api/v1')
MAX_ID = 2_147_483_647
COLORS = ('#64748B', '#2563EB', '#0891B2', '#059669', '#D97706', '#DC2626', '#7C3AED', '#DB2777')


class InvalidField(Exception):
    pass


class InvalidBody(Exception):
    pass


class UnsupportedBody(Exception):
    pass


@prompts.before_request
def require_account():
    # 业务路由统一要求登录，数据层使用 g.user_id 作为查询范围。
    return check_session(require_login=True)


prompts.after_request(no_cache)


@prompts.errorhandler(InvalidField)
def invalid_field(error):
    return invalid(*error.args)


@prompts.errorhandler(InvalidBody)
def invalid_body(_):
    return failure('INVALID_JSON', 'JSON 格式错误', 400)


@prompts.errorhandler(UnsupportedBody)
def unsupported_body(_):
    return failure('UNSUPPORTED_MEDIA_TYPE', '请求体必须为 JSON', 415)


@prompts.errorhandler(prompt_store.ResourceNotFound)
def not_found(_):
    return failure('RESOURCE_NOT_FOUND', '资源不存在', 404)


@prompts.errorhandler(prompt_store.VersionConflict)
def version_conflict(_):
    return failure('VERSION_CONFLICT', '提示词版本已变化，请重新加载后再编辑', 409)


@prompts.errorhandler(prompt_store.VersionUnchanged)
def version_unchanged(_):
    return failure('VERSION_UNCHANGED', '所选版本正文与当前版本一致', 409)


@prompts.errorhandler(generation_store.ModelDisabled)
def model_disabled(_):
    return failure('MODEL_INACTIVE', '所选模型已停用', 409)


@prompts.errorhandler(generation_store.ModelReferenced)
def model_referenced(_):
    return failure('RESOURCE_IN_USE', '已有生成记录引用该模型', 409)


@prompts.errorhandler(generation_store.OtherPromptVersion)
def other_prompt_version(_):
    return invalid('version_id', '须选择同一条提示词的版本')


@prompts.errorhandler(generation_store.ResultContentRequired)
def result_content_required(_):
    return invalid('output_text', '完整输出、星级评分、备注至少填写一项')


@prompts.errorhandler(jpype.JException)
def database_error(error):
    state = getattr(error, 'getSQLState', lambda: None)() or ''
    if state == '23505' and request.endpoint in ('prompts.create_category', 'prompts.create_tag', 'prompts.create_model',
                                                'prompts.edit_category', 'prompts.edit_tag', 'prompts.edit_model'):
        return failure('NAME_CONFLICT', '该名称已被使用', 409)
    if state == '23503' and request.endpoint == 'prompts.delete_model':
        return model_referenced(error)
    current_app.logger.error('提示词 JDBC 调用失败，SQLSTATE=%s', state or 'unknown')
    if state.startswith(('08', '28', '3D')):
        return failure('DB_UNAVAILABLE', '数据库连接不可用', 503)
    return failure('INTERNAL_ERROR', '提示词操作失败', 500)


def check_keys(fields, allowed):
    unknown = fields.keys() - allowed
    if unknown:
        raise InvalidField(sorted(unknown)[0], '未约定的字段')


def json_body(allowed):
    # 校验 JSON 格式和字段范围，业务参数交给各接口继续校验。
    if request.mimetype != 'application/json':
        raise UnsupportedBody
    try:
        body = request.get_json()
    except BadRequest:
        raise InvalidBody from None
    if not isinstance(body, dict) or not body:
        raise InvalidField('', '请求体必须是非空 JSON 对象')
    check_keys(body, allowed)
    return body


def text_value(value, name, limit, *, required=False, trim=False):
    if not isinstance(value, str) or '\x00' in value:
        raise InvalidField(name, '须为有效文本')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise InvalidField(name, '文本包含无效字符') from None
    value = value.strip() if trim else value
    if limit is None:
        if required and not value.strip():
            raise InvalidField(name, '不能为空白')
    elif len(value) > limit or (required and not value.strip()):
        raise InvalidField(name, f'最多 {limit} 个字符' + ('且不能为空白' if required else ''))
    return value


def positive_id(value, field):
    if type(value) is not int or not 1 <= value <= MAX_ID:
        raise InvalidField(field, f'须为 1 到 {MAX_ID} 的整数')
    return value


def tag_list(values):
    if not isinstance(values, list) or len(values) > 20:
        raise InvalidField('tag_ids', '最多传 20 个不同的标签 ID')
    ids = [positive_id(value, f'tag_ids[{i}]') for i, value in enumerate(values)]
    if len(ids) != len(set(ids)):
        raise InvalidField('tag_ids', '标签 ID 不可重复')
    return ids


def query_id(value, field):
    if not re.fullmatch(r'[0-9]{1,10}', value):
        raise InvalidField(field, '须为正整数')
    return positive_id(int(value), field)


def query_bool(args, field):
    if field not in args:
        return None
    if args[field] not in ('true', 'false'):
        raise InvalidField(field, '须为 true 或 false')
    return args[field] == 'true'


def list_args(default_size, more=()):
    args = request.args
    check_keys(args, {'q', 'page', 'page_size'}.union(more))
    for name in args:
        if len(args.getlist(name)) != 1:
            raise InvalidField(name, '查询参数不可重复')
    page = query_id(args.get('page', '1'), 'page')
    size = query_id(args.get('page_size', str(default_size)), 'page_size')
    if size > 100:
        raise InvalidField('page_size', '最大为 100')
    keyword = text_value(args.get('q', ''), 'q', 100, trim=True)
    return args, page, size, keyword


def prompt_values(*, create):
    allowed = {'title', 'content', 'description', 'category_id', 'tag_ids'}
    body = json_body(allowed if create else allowed | {'base_version_no', 'change_note'})
    if create:
        for field in ('title', 'content'):
            if field not in body:
                raise InvalidField(field, '必填字段')
    elif 'content' in body:
        positive_id(body.get('base_version_no'), 'base_version_no')
    else:
        for field in ('base_version_no', 'change_note'):
            if field in body:
                raise InvalidField(field, '仅在提交正文时使用')

    for name, limit in (('title', 100), ('content', 50000), ('description', 2000), ('change_note', 500)):
        if name in body:
            body[name] = text_value(body[name], name, limit, required=name in ('title', 'content'), trim=name == 'title')
    if body.get('category_id') is not None:
        positive_id(body['category_id'], 'category_id')
    if 'tag_ids' in body:
        body['tag_ids'] = tag_list(body['tag_ids'])
    return body


def check_prompt_id(prompt_id):
    if not 1 <= prompt_id <= MAX_ID:
        raise prompt_store.ResourceNotFound


@prompts.get('/prompts')
def list_prompts():
    # 校验 URL 查询参数，把筛选条件和值传给提示词数据层。
    args, page, size, keyword = list_args(12, ('category_id', 'uncategorized', 'tag_ids', 'is_favorite', 'sort'))
    category = query_id(args['category_id'], 'category_id') if 'category_id' in args else None
    uncategorized = query_bool(args, 'uncategorized')
    if uncategorized and category is not None:
        raise InvalidField('category_id', '指定分类与未分类筛选互斥')
    tags = []
    if 'tag_ids' in args:
        parts = args['tag_ids'].split(',', 20)
        if len(parts) > 20:
            raise InvalidField('tag_ids', '最多传 20 个不同的标签 ID')
        tags = tag_list([query_id(value, 'tag_ids') for value in parts])
    sort = args.get('sort', 'updated_desc')
    if sort not in prompt_store.SORTS:
        raise InvalidField('sort', '不支持的排序方式')
    favorite = query_bool(args, 'is_favorite')
    return success(prompt_store.list_prompts(g.user_id, page, size, keyword, category, uncategorized, tags, favorite, sort))


@prompts.post('/prompts')
def create_prompt():
    return success(prompt_store.create_prompt(g.user_id, prompt_values(create=True)), 201)


@prompts.get('/prompts/<int:prompt_id>')
def get_prompt(prompt_id):
    check_prompt_id(prompt_id)
    with prompt_store.transaction(snapshot=True) as db:
        return success(prompt_store.prompt_detail(db, g.user_id, prompt_id))


@prompts.get('/prompts/<int:prompt_id>/versions')
def list_versions(prompt_id):
    check_prompt_id(prompt_id)
    args, page, size, _ = list_args(20)
    check_keys(args, {'page', 'page_size'})
    return success(prompt_store.prompt_versions(g.user_id, prompt_id, page=page, size=size))


@prompts.get('/prompts/<int:prompt_id>/versions/<int:version_id>')
def get_version(prompt_id, version_id):
    check_prompt_id(prompt_id)
    check_prompt_id(version_id)
    return success(prompt_store.prompt_versions(g.user_id, prompt_id, version_id=version_id))


@prompts.post('/prompts/<int:prompt_id>/versions/<int:version_id>/restore')
def restore_version(prompt_id, version_id):
    # 读取客户端提交的基准版本，恢复成功后返回新版本。
    check_prompt_id(prompt_id)
    check_prompt_id(version_id)
    body = json_body({'base_version_no'})
    base_version_no = positive_id(body.get('base_version_no'), 'base_version_no')
    return success(prompt_store.restore_version(g.user_id, prompt_id, version_id, base_version_no), 201)


@prompts.patch('/prompts/<int:prompt_id>')
def update_prompt(prompt_id):
    check_prompt_id(prompt_id)
    return success(prompt_store.update_prompt(g.user_id, prompt_id, prompt_values(create=False)))


@prompts.delete('/prompts/<int:prompt_id>')
def delete_prompt(prompt_id):
    check_prompt_id(prompt_id)
    return success(prompt_store.delete_prompt(g.user_id, prompt_id))


@prompts.put('/prompts/<int:prompt_id>/favorite')
def set_favorite(prompt_id):
    check_prompt_id(prompt_id)
    body = json_body({'is_favorite'})
    if type(body.get('is_favorite')) is not bool:
        raise InvalidField('is_favorite', '须为布尔值')
    return success(prompt_store.set_favorite(g.user_id, prompt_id, body['is_favorite']))


def list_directory(resource):
    _, page, size, keyword = list_args(20)
    return success(prompt_store.list_directory(resource, g.user_id, page, size, keyword))


def directory_values(resource, *, create):
    is_tag = resource == 'tag'
    body = json_body({'name', 'color'} if is_tag else {'name'})
    if create or 'name' in body:
        body['name'] = text_value(body.get('name'), 'name', 30 if is_tag else 40, required=True, trim=True)
    if create and is_tag:
        body.setdefault('color', COLORS[0])
    if 'color' in body and body['color'] not in COLORS:
        raise InvalidField('color', '不支持的标签颜色')
    return body


def create_directory(resource):
    values = directory_values(resource, create=True)
    return success(prompt_store.create_directory(resource, g.user_id, values['name'], values.get('color')), 201)


def edit_directory(resource, item_id):
    check_prompt_id(item_id)
    return success(prompt_store.update_directory(resource, g.user_id, item_id, directory_values(resource, create=False)))


def delete_directory(resource, item_id):
    check_prompt_id(item_id)
    return success(prompt_store.delete_directory(resource, g.user_id, item_id))


@prompts.get('/categories')
def list_categories():
    return list_directory('category')


@prompts.post('/categories')
def create_category():
    return create_directory('category')


@prompts.patch('/categories/<int:category_id>')
def edit_category(category_id):
    return edit_directory('category', category_id)


@prompts.delete('/categories/<int:category_id>')
def delete_category(category_id):
    return delete_directory('category', category_id)


@prompts.get('/tags')
def list_tags():
    return list_directory('tag')


@prompts.post('/tags')
def create_tag():
    return create_directory('tag')


@prompts.patch('/tags/<int:tag_id>')
def edit_tag(tag_id):
    return edit_directory('tag', tag_id)


@prompts.delete('/tags/<int:tag_id>')
def delete_tag(tag_id):
    return delete_directory('tag', tag_id)


def model_values(*, create):
    body = json_body({'name', 'provider', 'is_active', 'remark'})
    for field in ('name', 'provider'):
        if create and field not in body:
            raise InvalidField(field, '必填字段')
        if field in body:
            body[field] = text_value(body[field], field, 100, required=True, trim=True)
    if 'remark' in body:
        body['remark'] = text_value(body['remark'], 'remark', 1000)
    if 'is_active' in body and type(body['is_active']) is not bool:
        raise InvalidField('is_active', '须为布尔值')
    return body


@prompts.get('/models')
def list_models():
    args, page, size, keyword = list_args(20, ('is_active',))
    return success(generation_store.list_models(g.user_id, page, size, keyword, query_bool(args, 'is_active')))


@prompts.post('/models')
def create_model():
    return success(generation_store.create_model(g.user_id, model_values(create=True)), 201)


@prompts.get('/models/<int:model_id>')
def get_model(model_id):
    check_prompt_id(model_id)
    with prompt_store.transaction(snapshot=True) as db:
        return success(generation_store.model_detail(db, g.user_id, model_id))


@prompts.patch('/models/<int:model_id>')
def edit_model(model_id):
    check_prompt_id(model_id)
    return success(generation_store.edit_model(g.user_id, model_id, model_values(create=False)))


@prompts.delete('/models/<int:model_id>')
def delete_model(model_id):
    check_prompt_id(model_id)
    return success(generation_store.delete_model(g.user_id, model_id))


def datetime_value(value, field):
    pattern = r'[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])'
    if isinstance(value, str) and re.fullmatch(pattern, value):
        try:
            return datetime.fromisoformat(value.upper())
        except ValueError:
            pass
    raise InvalidField(field, '须为带时区的有效日期时间')


def result_values(*, create):
    # 将时间、评分及空文本转换为数据层所需的值。
    body = json_body({'version_id', 'model_id', 'title', 'input_text', 'output_text', 'rating', 'remark',
                      'suggestion', 'generated_at'})
    for field in ('version_id', 'model_id'):
        if create or field in body:
            positive_id(body.get(field), field)
    if create or 'input_text' in body:
        body['input_text'] = text_value(body.get('input_text'), 'input_text', 50000, required=True)
    if 'title' in body:
        body['title'] = text_value(body['title'], 'title', 100, trim=True)
    for field, limit in (('output_text', 100000), ('remark', 1000)):
        if field in body:
            value = text_value(body[field], field, limit)
            body[field] = value if value.strip() else None
    if body.get('suggestion') is not None:
        body['suggestion'] = text_value(body['suggestion'], 'suggestion', None)
    rating = body.get('rating')
    if rating is not None:
        if type(rating) not in (int, float) or not 0 <= rating <= 5 or (rating * 2) % 1:
            raise InvalidField('rating', '须为 0 到 5 的数字，步长 0.5')
        body['rating'] = str(rating)
    if 'generated_at' in body:
        body['generated_at'] = datetime_value(body['generated_at'], 'generated_at')
    return body


@prompts.post('/results')
def create_result():
    return success(generation_store.create_result(g.user_id, result_values(create=True)), 201)


@prompts.get('/results')
def list_results():
    ids = ('prompt_id', 'version_id', 'model_id')
    times = ('generated_from', 'generated_before')
    args, page, size, keyword = list_args(12, (*ids, *times, 'sort'))
    if 'version_id' in args and 'prompt_id' not in args:
        raise InvalidField('version_id', '按版本筛选须同时提供提示词 ID')
    filters = {field: query_id(args[field], field) for field in ids if field in args}
    filters.update({field: datetime_value(args[field], field) for field in times if field in args})
    if all(field in filters for field in times) and filters['generated_from'] >= filters['generated_before']:
        raise InvalidField('generated_before', '结束时间须晚于开始时间')
    sort = args.get('sort', 'generated_desc')
    if sort not in generation_store.RESULT_SORTS:
        raise InvalidField('sort', '不支持的排序方式')
    return success(generation_store.list_results(g.user_id, page, size, keyword, filters, sort))


@prompts.get('/results/<int:result_id>')
def get_result(result_id):
    check_prompt_id(result_id)
    with prompt_store.transaction(snapshot=True) as db:
        return success(generation_store.result_detail(db, g.user_id, result_id))


@prompts.patch('/results/<int:result_id>')
def edit_result(result_id):
    check_prompt_id(result_id)
    return success(generation_store.edit_result(g.user_id, result_id, result_values(create=False)))


@prompts.delete('/results/<int:result_id>')
def delete_result(result_id):
    check_prompt_id(result_id)
    return success(generation_store.delete_result(g.user_id, result_id))


@prompts.get('/stats/overview')
def stats_overview():
    return success(stats_store.overview(g.user_id))


@prompts.get('/stats/categories')
def stats_categories():
    check_keys(request.args, set())
    return success(stats_store.prompt_distribution(g.user_id, 'category'))


@prompts.get('/stats/tags')
def stats_tags():
    check_keys(request.args, set())
    return success(stats_store.prompt_distribution(g.user_id, 'tag'))


@prompts.get('/stats/models')
def stats_models():
    return success(stats_store.models(g.user_id))


@prompts.get('/stats/iterations')
def stats_iterations():
    return success(stats_store.iterations(g.user_id))
