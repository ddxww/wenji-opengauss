from functools import lru_cache
from pathlib import Path

from .db import database_schema
from .jdbc import business_query, query, transaction


OVERVIEW_COUNTS = (
    'prompt_count', 'version_count', 'iteration_count', 'result_count',
    'covered_prompt_count', 'uncovered_prompt_count', 'category_count', 'tag_count', 'favorite_count',
)


def overview(user_id):
    with transaction() as db, business_query(db, 'statistics', 'stats_overview', user_id) as rows:
        rows.next()
        coverage = rows.getString('coverage_percent')
        return {**{name: rows.getLong(name) for name in OVERVIEW_COUNTS},
                'coverage_percent': float(coverage) if coverage is not None else None}


@lru_cache(maxsize=1)
def prompt_statistics():
    path = Path(__file__).resolve().parents[1] / 'sql' / 'queries' / 'prompt_stats.sql'
    sql = '\n'.join(line for line in path.read_text(encoding='utf-8').splitlines() if not line.startswith('--'))
    category, tag = (statement.strip() for statement in sql.split(';') if statement.strip())
    return {'category': category, 'tag': tag}


def prompt_distribution(user_id, resource):
    id_field, name_field = f'{resource}_id', f'{resource}_name'
    sql = prompt_statistics()[resource].replace('public.', f'"{database_schema()}".')
    items = []
    with transaction() as db, query(db, sql, (user_id,)) as rows:
        while rows.next():
            item_id = rows.getInt(id_field)
            items.append({id_field: None if rows.wasNull() else item_id,
                          name_field: rows.getString(name_field), 'prompt_count': rows.getLong('prompt_count')})
    return {'items': items}


def models(user_id):
    items = []
    with transaction() as db, business_query(db, 'statistics', 'stats_models', user_id) as rows:
        while rows.next():
            items.append({'model_id': rows.getInt('model_id'), 'model_name': rows.getString('model_name'),
                          'provider': rows.getString('provider'), 'is_active': rows.getBoolean('is_active'),
                          'result_count': rows.getLong('result_count')})
    return {'items': items}


def iterations(user_id):
    items = []
    with transaction() as db, business_query(db, 'statistics', 'stats_iterations', user_id) as rows:
        while rows.next():
            items.append({'prompt_id': rows.getInt('prompt_id'), 'title': rows.getString('title'),
                          'iteration_count': rows.getLong('iteration_count'),
                          'current_version_no': rows.getInt('current_version_no')})
    return {'items': items}
