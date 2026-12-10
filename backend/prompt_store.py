from .db import database_schema
from .jdbc import (
    business_query, count, execute, query, schema_sql, sql_file_statements, table, timestamp, transaction,
)


SORTS = ('updated_desc', 'updated_asc', 'created_desc', 'created_asc')

# 序号从零开始，对应交接 SQL 文件中语句的排列顺序。
PROMPT_STATEMENTS = {'create': 0, 'detail': 3, 'tags': 4, 'update': 6, 'delete': 7, 'favorite': 8}
DIRECTORY_STATEMENTS = {
    'category': {'list': 0, 'count': 1, 'create': 2, 'update': 3, 'lock': 4, 'unlink': 5, 'delete': 6},
    'tag': {'list': 7, 'count': 8, 'create': 9, 'update': 10, 'unlink': 12, 'delete': 13,
            'lock_many': 14, 'clear': 15, 'attach': 16},
}


def prompt_statement(name):
    return schema_sql(sql_file_statements('prompt_core.sql')[PROMPT_STATEMENTS[name]])


def directory_statement(resource, name):
    return schema_sql(sql_file_statements('prompt_directory.sql')[DIRECTORY_STATEMENTS[resource][name]])


class ResourceNotFound(Exception):
    pass


class VersionConflict(Exception):
    pass


class VersionUnchanged(Exception):
    pass


def check_category(db, user_id, category_id, *, lock=False):
    # 按当前用户校验分类归属。写操作可锁住该分类直到事务结束。
    if category_id is None:
        return
    sql = directory_statement('category', 'lock')
    if not lock:
        sql = sql.removesuffix('\nFOR UPDATE')
    with query(db, sql, (user_id, category_id)) as rows:
        if not rows.next():
            raise ResourceNotFound


def check_tags(db, user_id, tag_ids, *, lock=False):
    # 核对所有标签的归属。需要加锁时按 ID 顺序取得行锁。
    if not tag_ids:
        return
    sql = directory_statement('tag', 'lock_many')
    if not lock:
        sql = sql.removesuffix('\nFOR UPDATE')
    params = (user_id, ','.join(map(str, tag_ids)))
    with query(db, sql, params) as rows:
        for _ in tag_ids:
            if not rows.next():
                raise ResourceNotFound


def attach_tags(db, user_id, prompt_id, tag_ids):
    if tag_ids:
        params = (','.join(map(str, tag_ids)), user_id, prompt_id)
        if execute(db, directory_statement('tag', 'attach'), params) != len(tag_ids):
            raise ResourceNotFound


def append_version(db, prompt_id, number, content, note):
    # 把正文和修改说明写入版本表，调用方负责确定版本号。
    execute(db, f'''INSERT INTO {table('prompt_version')} (prompt_id, version_no, content, change_note)
                   VALUES (?, ?, ?, ?)''', (prompt_id, number, content, note))


def generation_results_available(db):
    return bool(count(db, '''SELECT COUNT(*) FROM information_schema.tables
                             WHERE table_schema = ? AND table_name = 'generation_result' ''',
                      (database_schema(),)))


def version_result_count(db, version_id_column='v.id'):
    # 统计版本关联的生成记录数。生成记录表尚未初始化时返回零。
    if generation_results_available(db):
        return f'(SELECT COUNT(*) FROM {table("generation_result")} r WHERE r.version_id = {version_id_column})'
    return '0'


def _prompt_rows(db, user_id, sql, params, *, detail=False):
    # 组装提示词和当前版本，再为本批提示词补上标签。
    items = {}
    with query(db, sql, params) as rows:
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
        sql = prompt_statement('tags').replace('IN (?)', f'IN ({marks})', 1)
        # 保持原接口按标签名称、ID排序。
        sql = sql.replace('ORDER BY relation.prompt_id, tag.id', 'ORDER BY relation.prompt_id, tag.name, tag.id')
        with query(db, sql, (user_id, *items)) as rows:
            while rows.next():
                items[rows.getInt('prompt_id')]['tags'].append({
                    'id': rows.getInt('tag_id'), 'name': rows.getString('name'), 'color': rows.getString('color'),
                })
    return list(items.values())


ACTIVE_OWNER = 'p.user_id = ? AND p.deleted_at IS NULL'


def prompt_detail(db, user_id, prompt_id):
    # 接口详情还需要当前版本关联的生成记录数。
    result_count = version_result_count(db, 'detail.version_id')
    sql = f'''SELECT detail.*, {result_count} AS result_count
              FROM ({prompt_statement('detail')}) AS detail'''
    items = _prompt_rows(db, user_id, sql, (user_id, prompt_id), detail=True)
    if not items:
        raise ResourceNotFound
    return items[0]


def list_prompts(user_id, page, size, keyword, category, uncategorized, tags, favorite, sort):
    # 列表和总数查询使用同一组筛选参数，并在同一快照下执行。
    page_sql, count_sql = map(schema_sql, sql_file_statements('prompt_search.sql'))
    params = (user_id, keyword, category, uncategorized, favorite, ','.join(map(str, tags)) or None)
    offset = (page - 1) * size
    with transaction(snapshot=True) as db:
        check_category(db, user_id, category)
        check_tags(db, user_id, tags)
        total = count(db, count_sql, params)
        items = _prompt_rows(db, user_id, page_sql, (*params, sort, size, offset)) if offset < total else []
    return {'items': items, 'page': page, 'page_size': size, 'total': total}


def prompt_versions(user_id, prompt_id, *, version_id=None, page=1, size=20):
    # 先取最大版本号用于标记当前版本，再按需查询列表或某一版本的完整正文。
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
    # 同一事务写入提示词主表、初始版本 V1 和标签关联。
    category = values.get('category_id')
    tags = values.get('tag_ids', [])
    with transaction() as db:
        check_category(db, user_id, category, lock=True)
        check_tags(db, user_id, tags, lock=True)
        params = (user_id, category, values['title'], values.get('description', ''))
        with query(db, prompt_statement('create'), params) as rows:
            if not rows.next():
                raise RuntimeError('提示词 INSERT 没有返回编号')
            prompt_id = rows.getInt(1)
        append_version(db, prompt_id, 1, values['content'], '初始版本')
        attach_tags(db, user_id, prompt_id, tags)
        return prompt_detail(db, user_id, prompt_id)


def lock_prompt(db, user_id, prompt_id):
    # 锁定当前用户的有效提示词，返回标题供生成记录自动命名。
    with business_query(db, 'writes', 'lock_prompt', user_id, prompt_id) as rows:
        if not rows.next():
            raise ResourceNotFound
        return rows.getString('title')


def update_prompt(user_id, prompt_id, values):
    # 按基准版本检查修改冲突。只改元数据时沿用原版本，正文改变才追加版本。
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
            execute(db, directory_statement('tag', 'clear'), (user_id, prompt_id))
            attach_tags(db, user_id, prompt_id, values['tag_ids'])

        if content_changed or values.keys() & {'title', 'description', 'category_id', 'tag_ids'}:
            params = (values.get('title'), 'description' in values, values.get('description'),
                      'category_id' in values, values.get('category_id'), user_id, prompt_id)
            with query(db, prompt_statement('update'), params) as rows:
                if not rows.next():
                    raise ResourceNotFound
        return prompt_detail(db, user_id, prompt_id)


def restore_version(user_id, prompt_id, source_id, base_version_no):
    # 将历史正文复制为一个新版本，在同一事务中刷新提示词的更新时间。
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
    # 通过删除时间标记软删除，历史版本和标签关联仍可供追溯。
    with transaction() as db, query(db, prompt_statement('delete'), (user_id, prompt_id)) as rows:
        if not rows.next():
            raise ResourceNotFound
        return {'id': prompt_id, 'deleted': True, 'deleted_at': timestamp(rows, 'deleted_at')}


def set_favorite(user_id, prompt_id, enabled):
    # 星标操作只改星标时间，重复加星保留原值。
    params = (enabled, user_id, prompt_id)
    with transaction() as db, query(db, prompt_statement('favorite'), params) as rows:
        if not rows.next():
            raise ResourceNotFound
        favorited_at = timestamp(rows, 'favorited_at')
        return {'prompt_id': prompt_id, 'is_favorite': favorited_at is not None, 'favorited_at': favorited_at}


def directory_rows(db, resource, params):
    # 同时返回全部引用数和未软删除提示词的引用数。
    sql = directory_statement(resource, 'list')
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
    with transaction(snapshot=True) as db:
        total = count(db, directory_statement(resource, 'count'), (user_id, keyword))
        items = directory_rows(db, resource, (user_id, None, keyword, size, (page - 1) * size))
    return {'items': items, 'page': page, 'page_size': size, 'total': total}


def create_directory(resource, user_id, name, color):
    params = (user_id, name) if resource == 'category' else (user_id, name, color)
    with transaction() as db, query(db, directory_statement(resource, 'create'), params) as rows:
        if not rows.next():
            raise RuntimeError('目录 INSERT 没有返回编号')
        result = {'id': rows.getInt('id'), 'name': name, 'prompt_count': 0, 'referenced_prompt_count': 0}
        if resource == 'tag':
            result['color'] = rows.getString('color')
    return result


def update_directory(resource, user_id, item_id, values):
    if resource == 'category':
        params = (values['name'], user_id, item_id)
    else:
        params = (values.get('name'), values.get('color'), user_id, item_id)
    with transaction() as db:
        with query(db, directory_statement(resource, 'update'), params) as rows:
            if not rows.next():
                raise ResourceNotFound
        return directory_rows(db, resource, (user_id, item_id, None, 1, 0))[0]


def delete_directory(resource, user_id, item_id):
    # 先解除提示词引用，再删除分类或标签，两个步骤一起提交。
    params = (user_id, item_id)
    with transaction() as db:
        if resource == 'category':
            check_category(db, user_id, item_id, lock=True)
        else:
            check_tags(db, user_id, [item_id], lock=True)
        execute(db, directory_statement(resource, 'unlink'), params)
        with query(db, directory_statement(resource, 'delete'), params) as rows:
            if not rows.next():
                raise ResourceNotFound
        return {'id': item_id, 'deleted': True}
