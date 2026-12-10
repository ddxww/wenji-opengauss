import argparse
import json
from secrets import token_hex, token_urlsafe

from .app import create_app
from .jdbc import count, execute, table, transaction


def check_directory_stats_and_favorites(call, client, other, headers, other_headers, tagged, category, tag):
    # 对照目录、星标和统计接口的返回结果，并查询数据库确认关联数据。
    prompt_id, category_id, tag_id = tagged['id'], category['id'], tag['id']
    prompt_path = f'/prompts/{prompt_id}'
    category_path, tag_path = f'/categories/{category_id}', f'/tags/{tag_id}'
    favorite_path = prompt_path + '/favorite'
    favorite = {'is_favorite': True}
    before = call(client, 'GET', prompt_path, 200)
    call(client, 'PUT', favorite_path, 400, 'CSRF_INVALID', json=favorite)
    call(client, 'PUT', favorite_path, 400, 'VALIDATION_ERROR', json={'is_favorite': 'true'}, headers=headers)
    call(other, 'PUT', favorite_path, 404, 'RESOURCE_NOT_FOUND', json=favorite, headers=other_headers)
    starred = call(client, 'PUT', favorite_path, 200, json=favorite, headers=headers)
    assert starred['prompt_id'] == prompt_id and starred['is_favorite'] and starred['favorited_at'] is not None
    assert call(client, 'PUT', favorite_path, 200, json=favorite, headers=headers) == starred
    updated = call(client, 'GET', prompt_path, 200)
    assert updated['favorited_at'] == starred['favorited_at'] and updated['updated_at'] == before['updated_at']
    assert call(client, 'GET', '/prompts?is_favorite=true', 200)['total'] >= 1

    cleared = {'prompt_id': prompt_id, 'is_favorite': False, 'favorited_at': None}
    assert call(client, 'PUT', favorite_path, 200, json={'is_favorite': False}, headers=headers) == cleared
    updated = call(client, 'GET', prompt_path, 200)
    assert updated['favorited_at'] is None and updated['updated_at'] == before['updated_at']
    assert updated['current_version'] == before['current_version']

    empty_category = call(client, 'POST', '/categories', 201, json={'name': '零使用分类'}, headers=headers)
    call(other, 'POST', '/categories', 201, json={'name': '他人分类'}, headers=other_headers)
    call(other, 'PATCH', category_path, 404, 'RESOURCE_NOT_FOUND', json={'name': '改名'}, headers=other_headers)
    call(other, 'DELETE', tag_path, 404, 'RESOURCE_NOT_FOUND', headers=other_headers)
    call(client, 'PATCH', category_path, 409, 'NAME_CONFLICT', json={'name': empty_category['name']}, headers=headers)
    renamed = call(client, 'PATCH', category_path, 200, json={'name': '分类已改名'}, headers=headers)
    assert renamed['id'] == category_id and renamed['name'] == '分类已改名'
    renamed = call(client, 'PATCH', tag_path, 200, json={'name': '标签已改名'}, headers=headers)
    assert renamed['id'] == tag_id and renamed['name'] == '标签已改名' and renamed['color'] == tag['color']
    recolored = call(client, 'PATCH', tag_path, 200, json={'color': '#059669'}, headers=headers)
    assert recolored['name'] == renamed['name'] and recolored['color'] == '#059669'

    extra_tags = [call(client, 'POST', '/tags', 201, json={'name': f'排行测试 {n}'}, headers=headers)
                  for n in range(11)]
    tag_ids = [tag_id, *(item['id'] for item in extra_tags)]
    call(client, 'POST', '/tags', 201, json={'name': '零使用标签'}, headers=headers)
    call(client, 'PATCH', prompt_path, 200, json={'tag_ids': tag_ids}, headers=headers)
    removed = call(client, 'POST', '/prompts', 201, headers=headers,
                   json={'title': '验证删除关联', 'content': '保留正文', 'category_id': category_id, 'tag_ids': [tag_id]})
    call(client, 'DELETE', f'/prompts/{removed["id"]}', 200, headers=headers)
    call(client, 'PUT', f'/prompts/{removed["id"]}/favorite', 404, 'RESOURCE_NOT_FOUND', json=favorite, headers=headers)
    current = call(client, 'GET', prompt_path, 200)
    assert current['category']['name'] == '分类已改名'
    assert any(item['id'] == tag_id and item['name'] == '标签已改名' and item['color'] == '#059669'
               for item in current['tags'])
    categories = call(client, 'GET', '/stats/categories', 200)['items']
    expected = {category_id, empty_category['id'], None}
    assert {item['category_id'] for item in categories} == expected
    category_counts = {item['category_id']: item['prompt_count'] for item in categories}
    assert category_counts[category_id] == call(client, 'GET', f'/prompts?category_id={category_id}', 200)['total']
    assert category_counts[empty_category['id']] == 0 and categories[-1]['category_id'] is None
    assert categories[-1]['category_name'] == '未分类'
    ranked = call(client, 'GET', '/stats/tags', 200)['items']
    assert len(ranked) == 10
    ranked_pairs = [(item['tag_id'], item['prompt_count']) for item in ranked]
    tag_counts = call(client, 'GET', '/tags', 200)['items']
    assert [item['prompt_count'] for item in tag_counts if item['id'] in tag_ids[1:]] == [1] * len(extra_tags)
    active_tags = [(item['id'], item['prompt_count']) for item in tag_counts if item['prompt_count']]
    assert ranked_pairs == sorted(active_tags, key=lambda item: (-item[1], item[0]))[:10]
    assert call(other, 'GET', '/stats/tags', 200)['items'] == []
    assert not ({item['category_id'] for item in call(other, 'GET', '/stats/categories', 200)['items']} & (expected - {None}))

    assert call(client, 'DELETE', category_path, 200, headers=headers) == {'id': category_id, 'deleted': True}
    assert call(client, 'DELETE', tag_path, 200, headers=headers) == {'id': tag_id, 'deleted': True}
    call(client, 'DELETE', tag_path, 404, 'RESOURCE_NOT_FOUND', headers=headers)
    current = call(client, 'GET', prompt_path, 200)
    assert current['category'] is None and {item['id'] for item in current['tags']} == set(tag_ids[1:])
    assert current['current_version'] == before['current_version']
    with transaction() as db:
        assert count(db, f'SELECT COUNT(*) FROM {table("prompt")} WHERE id = ? AND category_id IS NULL',
                     (removed['id'],)) == 1
        assert count(db, f'SELECT COUNT(*) FROM {table("prompt_tag")} WHERE tag_id = ?', (tag_id,)) == 0
        assert count(db, f'SELECT COUNT(*) FROM {table("prompt_version")} WHERE prompt_id = ?', (removed['id'],)) == 1


def main(*, extended=False):
    # 通过 HTTP 接口验证提示词业务，扩展模式额外覆盖历史版本和生成记录。
    app = create_app({'TESTING': True, 'SECRET_KEY': token_hex(32), 'SESSION_COOKIE_SECURE': True})
    base = 'https://localhost'
    root = '/api/v1'
    users = []
    evidence = {}

    def call(client, method, path, status, code='OK', **kwargs):
        reply = client.open(root + path, method=method, base_url=base, **kwargs)
        data = reply.get_json()
        if reply.status_code != status or data['code'] != code:
            raise RuntimeError(f'{method} {path}: {reply.status_code} {data["code"]}，预期 {status} {code}')
        return data['data']

    def login(client):
        csrf = call(client, 'GET', '/auth/csrf', 200)['csrf_token']
        password = token_urlsafe(24)
        credentials = {'username': 'prompt_test_' + token_hex(6), 'password': password}
        user = call(client, 'POST', '/auth/register', 201, json={**credentials, 'confirm_password': password},
                    headers={'X-CSRFToken': csrf})
        users.append(user['id'])
        token = call(client, 'POST', '/auth/login', 200, json=credentials, headers={'X-CSRFToken': csrf})['csrf_token']
        return {'X-CSRFToken': token}

    try:
        with app.test_client() as client:
            call(client, 'GET', '/prompts', 401, 'AUTH_REQUIRED')
            headers = login(client)
            other = app.test_client()
            other_headers = login(other)
            body = '  第一行\n第二行  '
            payload = {'title': '基础联调', 'content': body, 'category_id': None, 'tag_ids': []}
            created = call(client, 'POST', '/prompts', 201, json=payload, headers=headers)
            prompt_id = created['id']
            path = f'/prompts/{prompt_id}'
            assert created['current_version']['content'] == body
            assert created['current_version']['version_no'] == 1
            assert created['category'] is None and created['tags'] == []
            listed = call(client, 'GET', '/prompts', 200)
            assert listed['page_size'] == 12 and listed['total'] == 1
            assert listed['items'][0]['latest_version']['version_no'] == 1
            assert 'current_version' not in listed['items'][0]
            assert call(client, 'GET', path, 200)['current_version']['content'] == body
            if extended:
                evidence['v1_list'] = call(client, 'GET', '/prompts?page_size=6', 200)
                evidence['v1_detail'] = call(client, 'GET', path, 200)

            call(other, 'GET', path, 404, 'RESOURCE_NOT_FOUND')
            call(other, 'PATCH', path, 404, 'RESOURCE_NOT_FOUND', json={'title': '修改'}, headers=other_headers)
            call(other, 'DELETE', path, 404, 'RESOURCE_NOT_FOUND', headers=other_headers)
            foreign_tag = call(other, 'POST', '/tags', 201, json={'name': '他人标签'}, headers=other_headers)
            call(client, 'POST', '/prompts', 404, 'RESOURCE_NOT_FOUND',
                 json={**payload, 'tag_ids': [foreign_tag['id']]}, headers=headers)
            assert call(client, 'GET', '/prompts', 200)['total'] == 1
            tag = call(client, 'POST', '/tags', 201, json={'name': '本人的标签'}, headers=headers)
            category = call(client, 'POST', '/categories', 201, json={'name': '本人分类'}, headers=headers)
            tagged = call(client, 'POST', '/prompts', 201, json={**payload, 'category_id': category['id'],
                          'tag_ids': [tag['id']]}, headers=headers)
            assert tagged['tags'][0]['id'] == tag['id'] and tagged['category']['id'] == category['id']
            found = call(client, 'GET', f'/prompts?tag_ids={tag["id"]}&q=第一行', 200)
            assert [item['id'] for item in found['items']] == [tagged['id']]
            assert call(other, 'GET', '/prompts', 200)['total'] == 0
            assert call(client, 'GET', '/tags', 200)['items'][0]['prompt_count'] == 1
            assert call(client, 'GET', '/categories', 200)['items'][0]['prompt_count'] == 1

            if extended:
                other_tag = call(client, 'POST', '/tags', 201, json={'name': '第二个标签'}, headers=headers)
                tag_ids = [tag['id'], other_tag['id']]
                category_id = category['id']
                both = {'category_id': category_id, 'tag_ids': tag_ids, 'content': '联合筛选测试'}
                record = call(client, 'POST', '/prompts', 201,
                              json={**both, 'title': 'F02历史版本示例'}, headers=headers)
                for slot in range(6):
                    call(client, 'POST', '/prompts', 201, json={**both, 'title': f'同组记录 {slot + 1}'}, headers=headers)
                call(client, 'POST', '/prompts', 201, headers=headers,
                     json={**both, 'title': '只命中一个标签', 'tag_ids': [tag['id']]})
                search = f'/prompts?category_id={category_id}&tag_ids={tag_ids[0]},{tag_ids[1]}&q=联合筛选&page_size=6'
                first = call(client, 'GET', search, 200)
                second = call(client, 'GET', search + '&page=2', 200)
                assert first['page_size'] == second['page_size'] == 6
                assert first['total'] == second['total'] == 7
                assert len(first['items']) == 6 and len(second['items']) == 1
                assert len({x['id'] for x in first['items'] + second['items']}) == 7
                assert all(len(item['tags']) == 2 for item in first['items'] + second['items'])
                assert call(client, 'GET', '/prompts?uncategorized=true', 200)['total'] == 1
                assert call(client, 'GET', search + '&is_favorite=true', 200)['total'] == 0
                assert call(client, 'GET', search + '&is_favorite=false', 200)['total'] == 7
                call(client, 'PUT', f'/prompts/{record["id"]}/favorite', 200,
                     json={'is_favorite': True}, headers=headers)
                starred = call(client, 'GET', search + '&is_favorite=true', 200)
                assert starred['total'] == 1 and starred['items'][0]['id'] == record['id']
                assert call(client, 'GET', search + '&is_favorite=false', 200)['total'] == 6
                call(client, 'GET', '/prompts?has_results=true', 400, 'VALIDATION_ERROR')
                evidence['paging'] = {'total': first['total'], 'page_size': first['page_size'],
                                      'page_sizes': [len(first['items']), len(second['items'])]}

                record_path = f'/prompts/{record["id"]}'
                v1_id = record['current_version']['id']
                call(other, 'GET', record_path, 404, 'RESOURCE_NOT_FOUND')
                renamed = call(client, 'PATCH', record_path, 200, headers=headers, json={'title': 'F02历史版本示例（改标题）'})
                assert renamed['current_version']['id'] == v1_id and len(renamed['tags']) == 2
                changed = call(client, 'PATCH', record_path, 200, headers=headers,
                               json={'content': '新版正文 V2', 'base_version_no': 1, 'change_note': '更新正文'})
                assert changed['current_version']['version_no'] == 2
                call(client, 'PATCH', record_path, 409, 'VERSION_CONFLICT', headers=headers,
                     json={'content': '过期提交', 'base_version_no': 1})
                call(other, 'GET', f'{record_path}/versions', 404, 'RESOURCE_NOT_FOUND')
                call(other, 'GET', f'{record_path}/versions/{v1_id}', 404, 'RESOURCE_NOT_FOUND')

                models = call(client, 'GET', '/models?is_active=true', 200)
                assert models['total'] == 2
                model = call(client, 'POST', '/models', 201, headers=headers,
                             json={'name': '课程测试模型', 'provider': '实验'})
                model_id = model['id']
                model_path = f'/models/{model_id}'
                assert call(client, 'PATCH', model_path, 200, json={'is_active': False}, headers=headers)['is_active'] is False
                assert call(client, 'GET', '/models?is_active=false&q=实验', 200)['total'] == 1
                result_body = {'version_id': v1_id, 'model_id': model_id, 'input_text': '历史 V1 实际输入', 'rating': 0}
                call(client, 'POST', '/results', 409, 'MODEL_INACTIVE', json=result_body, headers=headers)
                call(other, 'GET', model_path, 404, 'RESOURCE_NOT_FOUND')
                call(client, 'PATCH', model_path, 200, json={'is_active': True}, headers=headers)
                call(client, 'POST', '/results', 400, 'VALIDATION_ERROR', json={**result_body, 'rating': 4.2}, headers=headers)
                result = call(client, 'POST', '/results', 201, headers=headers, json=result_body)
                assert result['rating'] == 0 and result['output_text'] == '' and result['version']['version_no'] == 1
                with transaction() as db:
                    assert count(db, f'''SELECT COUNT(*) FROM {table('generation_result')}
                                        WHERE id = ? AND version_id = ?''', (result['id'], v1_id)) == 1
                assert call(client, 'GET', f'/results/{result["id"]}', 200) == result
                call(other, 'GET', f'/results/{result["id"]}', 404, 'RESOURCE_NOT_FOUND')
                assert call(client, 'GET', '/results', 200)['items'][0]['id'] == result['id']
                prompt_results = f'/results?prompt_id={record["id"]}'
                assert call(client, 'GET', prompt_results, 200)['items'][0]['id'] == result['id']
                assert call(client, 'GET', f'{prompt_results}&version_id={v1_id}', 200)['total'] == 1

                history = call(client, 'GET', f'{record_path}/versions?page_size=6', 200)
                assert call(client, 'GET', f'{record_path}/versions', 200)['page_size'] == 20
                assert [v['version_no'] for v in history['items']] == [2, 1]
                assert [v['is_current'] for v in history['items']] == [True, False]
                assert [v['result_count'] for v in history['items']] == [0, 1]
                v1 = call(client, 'GET', f'{record_path}/versions/{v1_id}', 200)
                assert v1['content'] == both['content'] and v1['result_count'] == 1
                assert call(client, 'PATCH', model_path, 200, json={'is_active': False}, headers=headers)['result_count'] == 1
                assert call(client, 'GET', '/results', 200)['items'][0]['model']['is_active'] is False
                call(client, 'PATCH', model_path, 409, 'RESOURCE_IN_USE', json={'name': '改名'}, headers=headers)
                evidence['list'] = call(client, 'GET', '/prompts?page_size=6&q=F02历史版本示例', 200)
                evidence['detail'] = call(client, 'GET', record_path, 200)
                evidence['versions'] = history
                evidence['version'] = v1
                evidence['result'] = result

                restore_path = f'{record_path}/versions/{v1_id}/restore'
                call(other, 'POST', restore_path, 404, 'RESOURCE_NOT_FOUND',
                     json={'base_version_no': 2}, headers=other_headers)
                call(client, 'POST', restore_path, 409, 'VERSION_CONFLICT',
                     json={'base_version_no': 1}, headers=headers)
                restored = call(client, 'POST', restore_path, 201, json={'base_version_no': 2}, headers=headers)
                new_version = restored['current_version']
                assert new_version['version_no'] == 3 and new_version['content'] == both['content']
                assert new_version['change_note'] == '恢复自 V1' and restored['title'] == renamed['title']
                call(client, 'POST', restore_path, 409, 'VERSION_UNCHANGED',
                     json={'base_version_no': 3}, headers=headers)
                result_path = f'/results/{result["id"]}'
                assert call(client, 'GET', result_path, 200)['version_id'] == v1_id

                version_id = changed['current_version']['id']
                call(other, 'PATCH', result_path, 404, 'RESOURCE_NOT_FOUND', json={'rating': 5}, headers=other_headers)
                call(client, 'PATCH', result_path, 400, 'VALIDATION_ERROR', json={'rating': None}, headers=headers)
                call(client, 'PATCH', result_path, 400, 'VALIDATION_ERROR',
                     json={'version_id': tagged['current_version']['id']}, headers=headers)
                assert call(client, 'GET', result_path, 200)['rating'] == 0
                edited = call(client, 'PATCH', result_path, 200, headers=headers, json={
                    'version_id': version_id, 'rating': None, 'remark': '  补充说明  ', 'title': '',
                    'generated_at': '2026-12-03T02:30:00Z',
                })
                assert edited['version_id'] == version_id and edited['model_id'] == model_id
                assert edited['rating'] is None and edited['remark'] == '  补充说明  '
                assert edited['title'].endswith('V2 · 2026-12-03 10:30') and edited['created_at'] == result['created_at']
                call(client, 'PATCH', result_path, 400, 'VALIDATION_ERROR', json={'rating': 4.2}, headers=headers)
                call(other, 'DELETE', result_path, 404, 'RESOURCE_NOT_FOUND', headers=other_headers)
                call(client, 'DELETE', model_path, 409, 'RESOURCE_IN_USE', headers=headers)

                temporary = call(client, 'POST', '/models', 201, headers=headers,
                                 json={'name': '临时模型', 'provider': '实验'})
                temporary_path = f'/models/{temporary["id"]}'
                extra = call(client, 'POST', '/results', 201, headers=headers,
                             json={**result_body, 'model_id': temporary['id'], 'rating': 4.5})
                extra_path = f'/results/{extra["id"]}'
                call(client, 'PATCH', extra_path, 409, 'MODEL_INACTIVE', json={'model_id': model_id}, headers=headers)
                extra = call(client, 'PATCH', extra_path, 200, json={'model_id': models['items'][0]['id']}, headers=headers)
                assert extra['rating'] == 4.5
                assert call(client, 'DELETE', temporary_path, 200, headers=headers)['deleted'] is True

                overview = call(client, 'GET', '/stats/overview', 200)
                assert (overview['prompt_count'], overview['version_count'], overview['iteration_count']) == (10, 12, 2)
                assert (overview['result_count'], overview['covered_prompt_count'], overview['coverage_percent']) == (2, 1, 10)
                empty_overview = call(other, 'GET', '/stats/overview', 200)
                assert empty_overview['coverage_percent'] is None and empty_overview['result_count'] == 0
                model_stats = call(client, 'GET', '/stats/models', 200)['items']
                assert {item['result_count'] for item in model_stats} == {0, 1}
                assert any(item['model_id'] == model_id and not item['is_active'] and item['result_count'] == 1
                           for item in model_stats)
                assert call(client, 'GET', '/stats/iterations', 200)['items'] == [{
                    'prompt_id': record['id'], 'title': record['title'] + '（改标题）',
                    'iteration_count': 2, 'current_version_no': 3,
                }]

                assert call(client, 'DELETE', extra_path, 200, headers=headers) == {'id': extra['id'], 'deleted': True}
                call(client, 'GET', extra_path, 404, 'RESOURCE_NOT_FOUND')
                with transaction() as db:
                    assert count(db, f'SELECT COUNT(*) FROM {table("generation_result")} WHERE id = ?', (extra['id'],)) == 0
                call(client, 'DELETE', record_path, 200, headers=headers)
                call(client, 'GET', record_path, 404, 'RESOURCE_NOT_FOUND')
                assert call(client, 'GET', '/results', 200)['total'] == 0
                call(client, 'GET', f'{record_path}/versions', 404, 'RESOURCE_NOT_FOUND')
                assert call(client, 'GET', model_path, 200)['referenced_result_count'] == 1
                call(client, 'DELETE', model_path, 409, 'RESOURCE_IN_USE', headers=headers)
                assert call(client, 'GET', '/stats/overview', 200)['result_count'] == 0
                assert call(client, 'GET', '/stats/iterations', 200)['items'] == []
                with transaction() as db:
                    for resource, expected_count in (('prompt_version', 3), ('prompt_tag', 2)):
                        assert count(db, f'SELECT COUNT(*) FROM {table(resource)} WHERE prompt_id = ?',
                                     (record['id'],)) == expected_count
                evidence['restore_result_mutations_and_stats'] = 'passed'

            metadata = call(client, 'PATCH', path, 200, json={'title': '修改标题'}, headers=headers)
            assert metadata['current_version']['version_no'] == 1
            same = call(client, 'PATCH', path, 200, json={'content': body, 'base_version_no': 1}, headers=headers)
            assert same['current_version']['version_no'] == 1
            call(client, 'PATCH', path, 404, 'RESOURCE_NOT_FOUND',
                 json={'content': '回滚检查', 'base_version_no': 1, 'tag_ids': [foreign_tag['id']]}, headers=headers)
            assert call(client, 'GET', path, 200)['current_version']['version_no'] == 1
            changed = call(client, 'PATCH', path, 200,
                           json={'content': '正文 V2', 'base_version_no': 1, 'change_note': '测试修改'}, headers=headers)
            assert changed['current_version']['version_no'] == 2
            call(client, 'PATCH', path, 409, 'VERSION_CONFLICT',
                 json={'content': '过期正文', 'base_version_no': 1}, headers=headers)
            call(client, 'DELETE', path, 400, 'CSRF_INVALID')
            call(client, 'DELETE', path, 200, headers=headers)
            call(client, 'GET', path, 404, 'RESOURCE_NOT_FOUND')
            assert call(client, 'GET', '/prompts', 200)['total'] == (8 if extended else 1)
            with transaction() as db:
                assert count(db, f'SELECT COUNT(*) FROM {table("prompt_version")} WHERE prompt_id = ?', (prompt_id,)) == 2
            check_directory_stats_and_favorites(call, client, other, headers, other_headers, tagged, category, tag)
    finally:
        if users:
            with transaction() as db:
                for user_id in users:
                    owned = f'SELECT id FROM {table("prompt")} WHERE user_id = ?'
                    if extended:
                        execute(db, f'''DELETE FROM {table('generation_result')} WHERE version_id IN
                                    (SELECT id FROM {table('prompt_version')} WHERE prompt_id IN ({owned}))''', (user_id,))
                    for child in ('prompt_tag', 'prompt_version'):
                        execute(db, f'DELETE FROM {table(child)} WHERE prompt_id IN ({owned})', (user_id,))
                    for resource in ('prompt', 'category', 'tag', 'ai_model'):
                        execute(db, f'DELETE FROM {table(resource)} WHERE user_id = ?', (user_id,))
                    execute(db, f'DELETE FROM {table("app_user")} WHERE id = ?', (user_id,))
    print(json.dumps({'create_list_detail': 'passed', 'category_and_tag': 'passed', 'ownership': 'passed',
                      'favorite_updated_at_unchanged': 'passed', 'category_distribution_and_tag_top_10': 'passed',
                      'metadata_and_v2': 'passed', 'rollback_and_conflict': 'passed', 'soft_delete': 'passed',
                      'test_accounts_removed': len(users), **({'extended': evidence} if extended else {})}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--extended', action='store_true', help='验证 6 卡片分页、历史版本及生成记录，须先建生成记录表')
    main(extended=parser.parse_args().extended)
