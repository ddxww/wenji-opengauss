from datetime import datetime

from .jdbc import CHINA_TIME, business_query, count, execute, query, table, timestamp, transaction
from .prompt_store import ACTIVE_OWNER, ResourceNotFound, generation_results_available, lock_prompt


class ModelDisabled(Exception):
    pass


class ModelReferenced(Exception):
    pass


class OtherPromptVersion(Exception):
    pass


class ResultContentRequired(Exception):
    pass


def model_row(rows):
    return {'id': rows.getInt('id'), 'name': rows.getString('name'), 'provider': rows.getString('provider'),
            'is_active': rows.getBoolean('is_active'), 'remark': rows.getString('remark') or '',
            'result_count': rows.getLong('result_count'), 'referenced_result_count': rows.getLong('referenced_result_count')}


def model_counts(db):
    # 有效结果数用于展示，全部引用数用于判断模型能否删除或改名。
    if not generation_results_available(db):
        return '0 AS result_count, 0 AS referenced_result_count'
    return f'''(SELECT COUNT(*) FROM {table('generation_result')} r
                JOIN {table('prompt_version')} v ON v.id = r.version_id
                JOIN {table('prompt')} p ON p.id = v.prompt_id
                WHERE r.model_id = m.id AND p.user_id = m.user_id AND p.deleted_at IS NULL) AS result_count,
               (SELECT COUNT(*) FROM {table('generation_result')} r
                WHERE r.model_id = m.id) AS referenced_result_count'''


def model_detail(db, user_id, model_id):
    sql = f'''SELECT m.*, {model_counts(db)} FROM {table('ai_model')} m
              WHERE m.user_id = ? AND m.id = ?'''
    with query(db, sql, (user_id, model_id)) as rows:
        if not rows.next():
            raise ResourceNotFound
        return model_row(rows)


def list_models(user_id, page, size, keyword, active):
    # 在同一快照中计算总数并读取分页结果。
    source = f'FROM {table("ai_model")} m WHERE m.user_id = ?'
    params = [user_id]
    if keyword:
        source += ' AND (strpos(lower(m.name), lower(?)) > 0 OR strpos(lower(m.provider), lower(?)) > 0)'
        params.extend((keyword, keyword))
    if active is not None:
        source += ' AND m.is_active = ?'
        params.append(active)
    offset = (page - 1) * size
    with transaction(snapshot=True) as db:
        total = count(db, f'SELECT COUNT(*) {source}', params)
        items = []
        if offset < total:
            sql = f'''SELECT m.*, {model_counts(db)} {source}
                      ORDER BY m.name, m.provider, m.id LIMIT ? OFFSET ?'''
            with query(db, sql, (*params, size, offset)) as rows:
                while rows.next():
                    items.append(model_row(rows))
    return {'items': items, 'page': page, 'page_size': size, 'total': total}


def create_model(user_id, values):
    with transaction() as db:
        sql = f'''INSERT INTO {table('ai_model')} (user_id, name, provider, is_active, remark)
                  VALUES (?, ?, ?, ?, ?) RETURNING id'''
        params = (user_id, values['name'], values['provider'], values.get('is_active', True), values.get('remark', ''))
        with query(db, sql, params) as rows:
            rows.next()
            model_id = rows.getInt(1)
        return model_detail(db, user_id, model_id)


def lock_model(db, user_id, model_id):
    # 锁住当前用户的模型，返回启用状态供登记或编辑生成结果时检查。
    with business_query(db, 'writes', 'lock_model', user_id, model_id) as rows:
        if not rows.next():
            raise ResourceNotFound
        return rows.getBoolean('is_active')


def edit_model(user_id, model_id, values):
    # 模型被生成记录引用后仍可启停，但更改名称和服务商需要检查引用。
    with transaction() as db:
        lock_model(db, user_id, model_id)
        if values.keys() & {'name', 'provider'}:
            old = model_detail(db, user_id, model_id)
            if old['referenced_result_count'] and any(values.get(key, old[key]) != old[key] for key in ('name', 'provider')):
                raise ModelReferenced
        fields = [key for key in ('name', 'provider', 'remark', 'is_active') if key in values]
        assignments = ', '.join(key + ' = ?' for key in fields)
        execute(db, f'UPDATE {table("ai_model")} SET {assignments} WHERE id = ? AND user_id = ?',
                (*(values[key] for key in fields), model_id, user_id))
        return model_detail(db, user_id, model_id)


def delete_model(user_id, model_id):
    # 删除前锁定模型并检查生成记录引用，避免破坏历史追溯。
    with transaction() as db:
        lock_model(db, user_id, model_id)
        if generation_results_available(db):
            with business_query(db, 'writes', 'model_references', user_id, model_id) as rows:
                rows.next()
                if rows.getBoolean('has_references'):
                    raise ModelReferenced
            with business_query(db, 'writes', 'model_delete', user_id, model_id) as rows:
                if not rows.next():
                    raise ModelReferenced
        else:
            execute(db, f'DELETE FROM {table("ai_model")} WHERE user_id = ? AND id = ?', (user_id, model_id))
        return {'id': model_id, 'deleted': True}


def result_source():
    # 从生成记录关联到具体版本、提示词和模型，按提示词归属限制可见结果。
    return f'''FROM {table('generation_result')} r
               JOIN {table('prompt_version')} v ON v.id = r.version_id
               JOIN {table('prompt')} p ON p.id = v.prompt_id
               JOIN {table('ai_model')} m ON m.id = r.model_id AND m.user_id = p.user_id
               WHERE {ACTIVE_OWNER}'''


def result_rows(db, source, params, *, detail=False):
    # 列表返回文本预览，详情返回完整内容，两种查询共用结果组装。
    text_fields = 'r.input_text, r.output_text, r.suggestion' if detail else '''substring(r.input_text, 1, 160) AS input_preview,
        substring(r.output_text, 1, 160) AS output_preview, substring(r.remark, 1, 160) AS remark_preview'''
    sql = f'''SELECT r.id, r.version_id, r.model_id, r.title, r.generated_at, r.created_at, r.rating, r.remark,
                     p.id AS prompt_id, p.title AS prompt_title, v.version_no,
                     m.name AS model_name, m.provider, m.is_active, {text_fields} {source}'''
    items = []
    with query(db, sql, params) as rows:
        while rows.next():
            version, model, rating = rows.getInt('version_id'), rows.getInt('model_id'), rows.getString('rating')
            item = {'id': rows.getInt('id'), 'version_id': version, 'model_id': model,
                    'title': rows.getString('title'), 'prompt': {'id': rows.getInt('prompt_id'), 'title': rows.getString('prompt_title')},
                    'version': {'id': version, 'version_no': rows.getInt('version_no')},
                    'model': {'id': model, 'name': rows.getString('model_name'), 'provider': rows.getString('provider'),
                              'is_active': rows.getBoolean('is_active')},
                    'generated_at': timestamp(rows, 'generated_at'), 'created_at': timestamp(rows, 'created_at'),
                    'rating': float(rating) if rating is not None else None, 'remark': rows.getString('remark') or ''}
            for field in (('input_text', 'output_text') if detail else ('input_preview', 'output_preview', 'remark_preview')):
                item[field] = rows.getString(field) or ''
            if detail:
                item['suggestion'] = rows.getString('suggestion')
            items.append(item)
    return items


def result_detail(db, user_id, result_id):
    items = result_rows(db, result_source() + ' AND r.id = ?', (user_id, result_id), detail=True)
    if not items:
        raise ResourceNotFound
    return items[0]


def result_version(db, user_id, version_id):
    # 由版本 ID 查出所属提示词及版本号，供归属检查和自动命名使用。
    with business_query(db, 'writes', 'result_version', user_id, version_id) as rows:
        if not rows.next():
            raise ResourceNotFound
        return rows.getInt('prompt_id'), rows.getInt('version_no')


def result_title(prompt_title, version_no, generated):
    suffix = f" · V{version_no} · {generated.astimezone(CHINA_TIME):%Y-%m-%d %H:%M}"
    return prompt_title[:100 - len(suffix)] + suffix


def check_result_content(values):
    has_text = any((values.get(field) or '').strip() for field in ('output_text', 'remark'))
    if values.get('rating') is None and not has_text:
        raise ResultContentRequired


def create_result(user_id, values):
    # 锁定提示词和所选模型，确认模型已启用，再保存与具体版本关联的记录。
    check_result_content(values)
    version_id, model_id = values['version_id'], values['model_id']
    with transaction() as db:
        prompt_id, version_no = result_version(db, user_id, version_id)
        prompt_title = lock_prompt(db, user_id, prompt_id)
        if not lock_model(db, user_id, model_id):
            raise ModelDisabled
        generated = values.get('generated_at') or datetime.now(CHINA_TIME)
        title = values.get('title') or result_title(prompt_title, version_no, generated)
        sql = f'''INSERT INTO {table('generation_result')}
                  (version_id, model_id, title, input_text, output_text, rating, remark, generated_at, suggestion)
                  VALUES (?, ?, ?, ?, ?, CAST(? AS NUMERIC), ?, CAST(? AS TIMESTAMP WITH TIME ZONE), ?) RETURNING id'''
        params = (version_id, model_id, title, values['input_text'], values.get('output_text'), values.get('rating'),
                  values.get('remark'), generated.isoformat(), values.get('suggestion'))
        with query(db, sql, params) as rows:
            rows.next()
            result_id = rows.getInt(1)
        return result_detail(db, user_id, result_id)


def result_prompt_id(db, user_id, result_id):
    with business_query(db, 'writes', 'result_prompt', user_id, result_id) as rows:
        if not rows.next():
            raise ResourceNotFound
        return rows.getInt('prompt_id')


def edit_result(user_id, result_id, values):
    # 先锁定现有记录，把请求中的字段合并到原值，再验证版本和模型。
    with transaction() as db:
        prompt_id = result_prompt_id(db, user_id, result_id)
        prompt_title = lock_prompt(db, user_id, prompt_id)
        with business_query(db, 'writes', 'lock_result', user_id, result_id, prompt_id) as rows:
            if not rows.next():
                raise ResourceNotFound
            old_model = rows.getInt('model_id')
            merged = {field: rows.getString(field) for field in ('title', 'input_text', 'output_text', 'rating', 'remark')}
            merged['suggestion'] = rows.getString('suggestion')
            merged.update(version_id=rows.getInt('version_id'), model_id=old_model,
                          generated_at=datetime.fromisoformat(timestamp(rows, 'generated_at')))
        merged.update(values)
        check_result_content(merged)
        version_id, model_id = merged['version_id'], merged['model_id']
        version_prompt_id, version_no = result_version(db, user_id, version_id)
        if version_prompt_id != prompt_id:
            raise OtherPromptVersion
        if old_model != model_id and not lock_model(db, user_id, model_id):
            raise ModelDisabled
        generated = merged['generated_at']
        title = merged['title'] or result_title(prompt_title, version_no, generated)
        params = (user_id, result_id, prompt_id, version_id, model_id, title, merged['input_text'],
                  merged['output_text'], merged['rating'], merged['remark'], generated.isoformat(), merged['suggestion'])
        with business_query(db, 'writes', 'result_update', *params) as rows:
            if not rows.next():
                raise ResourceNotFound
        return result_detail(db, user_id, result_id)


def delete_result(user_id, result_id):
    with transaction() as db:
        prompt_id = result_prompt_id(db, user_id, result_id)
        lock_prompt(db, user_id, prompt_id)
        with business_query(db, 'writes', 'result_delete', user_id, result_id, prompt_id) as rows:
            if not rows.next():
                raise ResourceNotFound
        return {'id': result_id, 'deleted': True}


RESULT_SORTS = {'generated_desc': 'r.generated_at DESC, r.id DESC', 'generated_asc': 'r.generated_at, r.id',
                'created_desc': 'r.created_at DESC, r.id DESC', 'created_asc': 'r.created_at, r.id'}


def list_results(user_id, page, size, keyword, filters, sort):
    # 分页前应用关键词、版本、模型和时间范围筛选。
    source = result_source()
    params = [user_id]
    if keyword:
        fields = ('r.title', 'r.input_text', 'r.output_text', 'r.remark')
        source += ' AND (' + ' OR '.join(f'strpos(lower({field}), lower(?)) > 0' for field in fields) + ')'
        params.extend([keyword] * len(fields))
    offset = (page - 1) * size
    with transaction(snapshot=True) as db:
        if 'prompt_id' in filters:
            prompt_id = filters['prompt_id']
            if not count(db, f'SELECT COUNT(*) FROM {table("prompt")} p WHERE {ACTIVE_OWNER} AND p.id = ?', (user_id, prompt_id)):
                raise ResourceNotFound
            source += ' AND p.id = ?'
            params.append(prompt_id)
            if 'version_id' in filters:
                version_id = filters['version_id']
                if not count(db, f'SELECT COUNT(*) FROM {table("prompt_version")} WHERE prompt_id = ? AND id = ?', (prompt_id, version_id)):
                    raise ResourceNotFound
                source += ' AND v.id = ?'
                params.append(version_id)
        if 'model_id' in filters:
            model_id = filters['model_id']
            if not count(db, f'SELECT COUNT(*) FROM {table("ai_model")} WHERE user_id = ? AND id = ?', (user_id, model_id)):
                raise ResourceNotFound
            source += ' AND m.id = ?'
            params.append(model_id)
        for key, operator in (('generated_from', '>='), ('generated_before', '<')):
            if key in filters:
                source += f' AND r.generated_at {operator} CAST(? AS TIMESTAMP WITH TIME ZONE)'
                params.append(filters[key].isoformat())
        total = count(db, f'SELECT COUNT(*) {source}', params)
        items = result_rows(db, source + ' ORDER BY ' + RESULT_SORTS[sort] + ' LIMIT ? OFFSET ?',
                            (*params, size, offset)) if offset < total else []
    return {'items': items, 'page': page, 'page_size': size, 'total': total}
