from .db import database_schema
from .jdbc import business_query, count, execute, query, table, timestamp, transaction


SORTS = {
    'updated_desc': 'p.updated_at DESC, p.id DESC',
    'updated_asc': 'p.updated_at ASC, p.id ASC',
    'created_desc': 'p.created_at DESC, p.id DESC',
    'created_asc': 'p.created_at ASC, p.id ASC',
}


class ResourceNotFound(Exception):
    pass


class VersionConflict(Exception):
    pass


class VersionUnchanged(Exception):
    pass


def check_category(db, user_id, category_id, *, lock=False):
    if category_id is None:
        return
    sql = f'SELECT id FROM {table("category")} WHERE user_id = ? AND id = ?'
    with query(db, sql + (' FOR UPDATE' if lock else ''), (user_id, category_id)) as rows:
        if not rows.next():
            raise ResourceNotFound


def check_tags(db, user_id, tag_ids, *, lock=False):
    if not tag_ids:
        return
    marks = ', '.join('?' for _ in tag_ids)
    sql = f'SELECT id FROM {table("tag")} WHERE user_id = ? AND id IN ({marks}) ORDER BY id'
    with query(db, sql + (' FOR UPDATE' if lock else ''), (user_id, *tag_ids)) as rows:
        for _ in tag_ids:
            if not rows.next():
                raise ResourceNotFound


def attach_tags(db, prompt_id, tag_ids):
    for tag_id in tag_ids:
        execute(db, f'INSERT INTO {table("prompt_tag")} (prompt_id, tag_id) VALUES (?, ?)', (prompt_id, tag_id))


def append_version(db, prompt_id, number, content, note):
    execute(db, f'''INSERT INTO {table('prompt_version')} (prompt_id, version_no, content, change_note)
                   VALUES (?, ?, ?, ?)''', (prompt_id, number, content, note))


def _prompt_source():
    return f'''FROM {table('prompt')} p
         JOIN {table('prompt_version')} v ON v.prompt_id = p.id AND v.version_no = (
             SELECT MAX(l.version_no) FROM {table('prompt_version')} l WHERE l.prompt_id = p.id
         )'''


def generation_results_available(db):
    return bool(count(db, '''SELECT COUNT(*) FROM information_schema.tables
                             WHERE table_schema = ? AND table_name = 'generation_result' ''',
                      (database_schema(),)))


def version_result_count(db):
    if generation_results_available(db):
        return f'(SELECT COUNT(*) FROM {table("generation_result")} r WHERE r.version_id = v.id)'
    return '0'


def _prompt_rows(db, user_id, condition, params, *, detail=False, order='', limit=()):
    full_fields = ', v.content, v.change_note' if detail else ''
    version_count = f', {version_result_count(db)} AS result_count' if detail else ''

    sql = f'''SELECT p.id, p.title, p.description, p.created_at, p.updated_at, p.favorited_at,
                     c.id AS category_id, c.name AS category_name, v.id AS version_id,
                     v.version_no, v.created_at AS version_created_at,
                     substring(v.content, 1, 160) AS content_preview{full_fields}{version_count}
              {_prompt_source()}
              LEFT JOIN {table('category')} c ON c.id = p.category_id AND c.user_id = p.user_id
              WHERE {condition}{order}{' LIMIT ? OFFSET ?' if limit else ''}'''
    items = {}
    with query(db, sql, (*params, *limit)) as rows:
        while rows.next():
            prompt_id = rows.getInt('id')
            category_id = rows.getInt('category_id')
            category = None if rows.wasNull() else {'id': category_id, 'name': rows.getString('category_name')}
            latest = {'id': rows.getInt('version_id'), 'version_no': rows.getInt('version_no'),
                      'created_at': timestamp(rows, 'version_created_at')}
            favorited_at = timestamp(rows, 'favorited_at')
            item = {'id': prompt_id, 'title': rows.getString('title'),
                    'description': rows.getString('description') or '', 'category': category,
                    'tags': [], 'is_favorite': favorited_at is not None, 'favorited_at': favorited_at,
                    'created_at': timestamp(rows, 'created_at'), 'updated_at': timestamp(rows, 'updated_at'),
                    'latest_version': latest, 'content_preview': rows.getString('content_preview')}
            if detail:
                item['current_version'] = {**latest, 'prompt_id': prompt_id, 'is_current': True,
                                           'content': rows.getString('content'),
                                           'change_note': rows.getString('change_note') or '',
                                           'result_count': rows.getLong('result_count')}
            items[prompt_id] = item
    if items:
        marks = ', '.join('?' for _ in items)
        sql = f'''SELECT pt.prompt_id, t.id, t.name, t.color FROM {table('prompt_tag')} pt
                  JOIN {table('tag')} t ON t.id = pt.tag_id
                  WHERE t.user_id = ? AND pt.prompt_id IN ({marks}) ORDER BY t.name, t.id'''
        with query(db, sql, (user_id, *items)) as rows:
            while rows.next():
                items[rows.getInt('prompt_id')]['tags'].append({
                    'id': rows.getInt('id'), 'name': rows.getString('name'), 'color': rows.getString('color'),
                })
    return list(items.values())


ACTIVE_OWNER = 'p.user_id = ? AND p.deleted_at IS NULL'


def prompt_detail(db, user_id, prompt_id):
    items = _prompt_rows(db, user_id, ACTIVE_OWNER + ' AND p.id = ?', (user_id, prompt_id), detail=True)
    if not items:
        raise ResourceNotFound
    return items[0]


def list_prompts(user_id, page, size, keyword, category, uncategorized, tags, favorite, sort):
    where = [ACTIVE_OWNER]
    params = [user_id]
    if keyword:
        where.append('(' + ' OR '.join(f'strpos(lower({field}), lower(?)) > 0'
                                       for field in ('p.title', 'p.description', 'v.content')) + ')')
        params.extend([keyword] * 3)
    if category is not None:
        where.append('p.category_id = ?')
        params.append(category)
    if uncategorized:
        where.append('p.category_id IS NULL')
    if favorite is not None:
        where.append('p.favorited_at IS NOT NULL' if favorite else 'p.favorited_at IS NULL')
    for tag_id in tags:
        where.append(f'EXISTS (SELECT 1 FROM {table("prompt_tag")} pt WHERE pt.prompt_id = p.id AND pt.tag_id = ?)')
        params.append(tag_id)
    condition = ' AND '.join(where)
    with transaction(snapshot=True) as db:
        check_category(db, user_id, category)
        check_tags(db, user_id, tags)
        total = count(db, f'SELECT COUNT(*) {_prompt_source()} WHERE {condition}', params)
        items = _prompt_rows(db, user_id, condition, params, order=' ORDER BY ' + SORTS[sort],
                             limit=(size, (page - 1) * size)) if (page - 1) * size < total else []
    return {'items': items, 'page': page, 'page_size': size, 'total': total}


def prompt_versions(user_id, prompt_id, *, version_id=None, page=1, size=20):
    offset = (page - 1) * size
    with transaction(snapshot=True) as db:
        source = f'''FROM {table('prompt_version')} v JOIN {table('prompt')} p ON p.id = v.prompt_id
                     WHERE {ACTIVE_OWNER} AND p.id = ?'''
        params = (user_id, prompt_id)
        with query(db, f'SELECT MAX(v.version_no), COUNT(*) {source}', params) as rows:
            rows.next()
            current_number, total = rows.getInt(1), rows.getLong(2)
        if not total:
            raise ResourceNotFound
        if version_id is not None:
            source += ' AND v.id = ?'
            params += (version_id,)
            text_field, text_sql = 'content', 'v.content'
        else:
            source += ' ORDER BY v.version_no DESC, v.id DESC LIMIT ? OFFSET ?'
            params += (size, offset)
            text_field, text_sql = 'content_preview', 'substring(v.content, 1, 160)'
        items = []
        if version_id is not None or offset < total:
            sql = f'''SELECT v.id, v.version_no, v.change_note, v.created_at,
                             {text_sql} AS body, {version_result_count(db)} AS result_count {source}'''
            with query(db, sql, params) as rows:
                while rows.next():
                    version_no = rows.getInt('version_no')
                    items.append({'id': rows.getInt('id'), 'prompt_id': prompt_id,
                                  'version_no': version_no, 'change_note': rows.getString('change_note') or '',
                                  'created_at': timestamp(rows, 'created_at'), 'is_current': version_no == current_number,
                                  'result_count': rows.getLong('result_count'), text_field: rows.getString('body')})
        if version_id is not None:
            if not items:
                raise ResourceNotFound
            return items[0]
    return {'items': items, 'page': page, 'page_size': size, 'total': total}


def create_prompt(user_id, values):
    category = values.get('category_id')
    tags = values.get('tag_ids', [])
    with transaction() as db:
        check_category(db, user_id, category, lock=True)
        check_tags(db, user_id, tags, lock=True)
        sql = f'''INSERT INTO {table('prompt')} (user_id, category_id, title, description)
                  VALUES (?, ?, ?, ?) RETURNING id'''
        with query(db, sql, (user_id, category, values['title'], values.get('description', ''))) as rows:
            if not rows.next():
                raise RuntimeError('提示词 INSERT 没有返回编号')
            prompt_id = rows.getInt(1)
        append_version(db, prompt_id, 1, values['content'], '初始版本')
        attach_tags(db, prompt_id, tags)
        return prompt_detail(db, user_id, prompt_id)


def lock_prompt(db, user_id, prompt_id):
    with query(db, f'''SELECT title FROM {table('prompt')}
                      WHERE user_id = ? AND id = ? AND deleted_at IS NULL FOR UPDATE''', (user_id, prompt_id)) as rows:
        if not rows.next():
            raise ResourceNotFound
        return rows.getString(1)


def update_prompt(user_id, prompt_id, values):
    with transaction() as db:
        # 和目录删除使用相同顺序，避免提示词行与目录行相互等待。
        if 'category_id' in values:
            check_category(db, user_id, values['category_id'], lock=True)
        if 'tag_ids' in values:
            check_tags(db, user_id, values['tag_ids'], lock=True)
        lock_prompt(db, user_id, prompt_id)
        content_changed = False
        if 'content' in values:
            # 在行锁之后发出新查询，读取此前提交的最新版本。
            sql = f'''SELECT version_no, content FROM {table('prompt_version')}
                      WHERE prompt_id = ? ORDER BY version_no DESC LIMIT 1'''
            with query(db, sql, (prompt_id,)) as rows:
                if not rows.next():
                    raise RuntimeError('提示词没有初始版本')
                current_number, current_content = rows.getInt(1), rows.getString(2)
            if values['base_version_no'] != current_number:
                raise VersionConflict
            if values['content'] != current_content:
                append_version(db, prompt_id, current_number + 1, values['content'], values.get('change_note', ''))
                content_changed = True

        if 'tag_ids' in values:
            execute(db, f'DELETE FROM {table("prompt_tag")} WHERE prompt_id = ?', (prompt_id,))
            attach_tags(db, prompt_id, values['tag_ids'])

        fields = [field for field in ('title', 'description', 'category_id') if field in values]
        if fields or content_changed or 'tag_ids' in values:
            assignments = ', '.join([*(field + ' = ?' for field in fields), 'updated_at = CURRENT_TIMESTAMP'])
            execute(db, f'UPDATE {table("prompt")} SET {assignments} WHERE id = ? AND user_id = ?',
                    (*(values[field] for field in fields), prompt_id, user_id))
        return prompt_detail(db, user_id, prompt_id)


def restore_version(user_id, prompt_id, source_id, base_version_no):
    with transaction() as db:
        lock_prompt(db, user_id, prompt_id)
        params = (user_id, prompt_id, source_id, base_version_no)
        with business_query(db, 'writes', 'restore_check', *params) as rows:
            if not rows.next():
                raise ResourceNotFound
            code = rows.getString('code')
        if code == 'VERSION_CONFLICT':
            raise VersionConflict
        if code == 'VERSION_UNCHANGED':
            raise VersionUnchanged
        if code == 'RESOURCE_NOT_FOUND':
            raise ResourceNotFound
        with business_query(db, 'writes', 'restore_insert', *params) as rows:
            if not rows.next():
                raise VersionConflict
        with business_query(db, 'writes', 'restore_touch', user_id, prompt_id) as rows:
            if not rows.next():
                raise ResourceNotFound
        return prompt_detail(db, user_id, prompt_id)


def delete_prompt(user_id, prompt_id):
    with transaction() as db:
        sql = f'''UPDATE {table('prompt')} SET deleted_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                  WHERE id = ? AND user_id = ? AND deleted_at IS NULL RETURNING deleted_at'''
        with query(db, sql, (prompt_id, user_id)) as rows:
            if not rows.next():
                raise ResourceNotFound
            return {'id': prompt_id, 'deleted': True, 'deleted_at': timestamp(rows, 'deleted_at')}


def set_favorite(user_id, prompt_id, enabled):
    sql = f'''UPDATE {table('prompt')}
              SET favorited_at = CASE WHEN CAST(? AS BOOLEAN)
                                      THEN COALESCE(favorited_at, CURRENT_TIMESTAMP) ELSE NULL END
              WHERE user_id = ? AND id = ? AND deleted_at IS NULL RETURNING favorited_at'''
    with transaction() as db, query(db, sql, (enabled, user_id, prompt_id)) as rows:
        if not rows.next():
            raise ResourceNotFound
        favorited_at = timestamp(rows, 'favorited_at')
        return {'prompt_id': prompt_id, 'is_favorite': favorited_at is not None, 'favorited_at': favorited_at}


def directory_rows(db, resource, source, params):
    prompt_table = table('prompt')
    if resource == 'category':
        fields = 'd.id, d.name'
        references = f'FROM {prompt_table} p WHERE p.category_id = d.id AND p.user_id = d.user_id'
    else:
        fields = 'd.id, d.name, d.color'
        references = (f'FROM {table("prompt_tag")} pt JOIN {prompt_table} p ON p.id = pt.prompt_id'
                      ' WHERE pt.tag_id = d.id AND p.user_id = d.user_id')
    sql = f'''SELECT {fields}, (SELECT COUNT(*) {references}) AS referenced_prompt_count,
                     (SELECT COUNT(*) {references} AND p.deleted_at IS NULL) AS prompt_count
              {source}'''
    items = []
    with query(db, sql, params) as rows:
        while rows.next():
            item = {'id': rows.getInt('id'), 'name': rows.getString('name'),
                    'prompt_count': rows.getLong('prompt_count'),
                    'referenced_prompt_count': rows.getLong('referenced_prompt_count')}
            if resource == 'tag':
                item['color'] = rows.getString('color')
            items.append(item)
    return items


def list_directory(resource, user_id, page, size, keyword):
    source = f'FROM {table(resource)} d WHERE d.user_id = ?'
    params = (user_id,)
    if keyword:
        source += ' AND strpos(lower(d.name), lower(?)) > 0'
        params += (keyword,)
    with transaction(snapshot=True) as db:
        total = count(db, f'SELECT COUNT(*) {source}', params)
        items = directory_rows(db, resource, source + ' ORDER BY d.name, d.id LIMIT ? OFFSET ?',
                               (*params, size, (page - 1) * size))
    return {'items': items, 'page': page, 'page_size': size, 'total': total}


def create_directory(resource, user_id, name, color):
    with transaction() as db:
        if resource == 'category':
            sql = f'INSERT INTO {table(resource)} (user_id, name) VALUES (?, ?) RETURNING id'
            params = (user_id, name)
        else:
            sql = f'INSERT INTO {table(resource)} (user_id, name, color) VALUES (?, ?, ?) RETURNING id'
            params = (user_id, name, color)
        with query(db, sql, params) as rows:
            if not rows.next():
                raise RuntimeError('目录 INSERT 没有返回编号')
            result = {'id': rows.getInt(1), 'name': name, 'prompt_count': 0, 'referenced_prompt_count': 0}
    if resource == 'tag':
        result['color'] = color
    return result


def update_directory(resource, user_id, item_id, values):
    assignments = ', '.join(f'{field} = ?' for field in values)
    with transaction() as db:
        changed = execute(db, f'UPDATE {table(resource)} SET {assignments} WHERE user_id = ? AND id = ?',
                          (*values.values(), user_id, item_id))
        if not changed:
            raise ResourceNotFound
        return directory_rows(db, resource, f'FROM {table(resource)} d WHERE d.user_id = ? AND d.id = ?',
                              (user_id, item_id))[0]


def delete_directory(resource, user_id, item_id):
    with transaction() as db:
        if resource == 'category':
            check_category(db, user_id, item_id, lock=True)
            execute(db, f'UPDATE {table("prompt")} SET category_id = NULL WHERE user_id = ? AND category_id = ?',
                    (user_id, item_id))
        else:
            check_tags(db, user_id, [item_id], lock=True)
            execute(db, f'DELETE FROM {table("prompt_tag")} WHERE tag_id = ?', (item_id,))
        if not execute(db, f'DELETE FROM {table(resource)} WHERE user_id = ? AND id = ?', (user_id, item_id)):
            raise ResourceNotFound
        return {'id': item_id, 'deleted': True}
