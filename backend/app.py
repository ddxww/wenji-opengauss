import os
from contextlib import closing
from pathlib import Path

import click
import jpype
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from .auth import auth
from .config import load_local_config
from .db import connect, database_schema
from .prompts import prompts


def apply_schema(filename):
    # 在目标库执行仓库里的建表脚本，整份脚本在同一个事务中提交。
    path = Path(__file__).resolve().parents[1] / 'sql' / filename
    try:
        if database_schema() != 'public':
            raise ValueError('此初始化脚本使用 public schema')
        with connect() as db, closing(db.createStatement()) as statement:
            with closing(statement.executeQuery('SELECT current_database()')) as rows:
                if not rows.next() or rows.getString(1) != 'wenji':
                    raise ValueError('此初始化脚本仅用于 wenji 库')
            db.setAutoCommit(False)
            try:
                for sql in path.read_text(encoding='utf-8').split(';'):
                    if sql.strip():
                        statement.execute(sql)
                db.commit()
            except Exception:
                db.rollback()
                raise
    except jpype.JException as error:
        state = getattr(error, 'getSQLState', lambda: None)()
        raise click.ClickException(f'建表失败，SQLSTATE {state or "未知"}。请检查是否已建表或权限不足。') from None
    except (OSError, ValueError) as error:
        raise click.ClickException(str(error)) from None


def create_app(test_config=None):
    # 创建 Flask 应用，注册账号和业务蓝图，并统一处理 HTTP 异常。
    load_local_config()
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get('WENJI_SECRET_KEY'),
        SESSION_COOKIE_NAME='wenji_session',
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('WENJI_COOKIE_SECURE', '1') == '1',
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=8 * 3600,
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    app.register_blueprint(auth)
    app.register_blueprint(prompts)

    @app.get('/api/v1/health')
    def health():
        response = jsonify(code='OK', message='ok', data={'service': 'wenji', 'status': 'up'})
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        codes = {404: 'RESOURCE_NOT_FOUND', 405: 'METHOD_NOT_ALLOWED',
                 413: 'PAYLOAD_TOO_LARGE', 500: 'INTERNAL_ERROR'}
        response = error.get_response()
        response.set_data(app.json.dumps(dict(code=codes.get(error.code, 'INTERNAL_ERROR'),
                                              message=error.name, data=None, errors=[])))
        response.content_type = 'application/json'
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.cli.command('init-auth-db')
    def init_auth_db():
        """在 wenji 的 public schema 初始化账号及模型表。"""
        apply_schema('01_auth_tables.sql')
        click.echo('已创建 public.app_user 和 public.ai_model。')

    @app.cli.command('init-prompt-db')
    def init_prompt_db():
        """初始化提示词、版本、分类和标签相关表。"""
        apply_schema('02_prompt_tables.sql')
        click.echo('已创建 category、tag、prompt、prompt_version、prompt_tag。')

    @app.cli.command('init-result-db')
    def init_result_db():
        """在 wenji 中创建生成记录表。"""
        apply_schema('03_generation_results.sql')
        click.echo('已创建 public.generation_result。')

    return app
