from contextlib import closing
from datetime import datetime, timedelta, timezone

import jpype

from .db import connect, database_schema


BEIJING = timezone(timedelta(hours=8))
# 调整展示用种子清单不需要变更接口或表结构。
DEFAULT_MODELS = (('DeepSeek-V3', 'DeepSeek'), ('GPT-4o', 'OpenAI'))


class UsernameConflict(Exception):
    pass


def _user_row(rows):
    # 将 JDBC 结果转换为接口需要的用户信息，注册时间使用北京时间。
    instant = rows.getTimestamp('created_at').toInstant()
    created_at = datetime.fromtimestamp(instant.getEpochSecond(), tz=BEIJING)
    created_at += timedelta(microseconds=instant.getNano() // 1000)
    return {'id': rows.getInt('id'), 'username': rows.getString('username'),
            'created_at': created_at.isoformat(timespec='seconds')}


def register_user(username, password_hash):
    # 账号和默认 AI 模型在同一个事务中写入，任一步失败都回滚。
    schema = database_schema()
    with connect() as db:
        db.setAutoCommit(False)
        try:
            sql = (f'INSERT INTO "{schema}".app_user (username, password_hash) '
                   'VALUES (?, ?) RETURNING id, username, created_at')
            try:
                with closing(db.prepareStatement(sql)) as statement:
                    statement.setString(1, username)
                    statement.setString(2, password_hash)
                    with closing(statement.executeQuery()) as rows:
                        if not rows.next():
                            raise RuntimeError('用户 INSERT 未返回记录')
                        user = _user_row(rows)
            except jpype.JException as error:
                if getattr(error, 'getSQLState', lambda: None)() == '23505':
                    raise UsernameConflict from None
                raise

            sql = f'INSERT INTO "{schema}".ai_model (user_id, name, provider) VALUES (?, ?, ?)'
            with closing(db.prepareStatement(sql)) as statement:
                for name, provider in DEFAULT_MODELS:
                    statement.setInt(1, user['id'])
                    statement.setString(2, name)
                    statement.setString(3, provider)
                    statement.executeUpdate()
            db.commit()
        except Exception:
            db.rollback()
            raise
    return user


def _find_user(column, value):
    # 通过用户名或用户 ID 读取账号，密码哈希供登录验证使用。
    schema = database_schema()
    sql = f'SELECT id, username, created_at, password_hash FROM "{schema}".app_user WHERE {column} = ?'
    with connect() as db, closing(db.prepareStatement(sql)) as statement:
        if column == 'id':
            statement.setInt(1, value)
        else:
            statement.setString(1, value)
        with closing(statement.executeQuery()) as rows:
            if not rows.next():#不存在返回不存在
                return None
            return _user_row(rows), rows.getString('password_hash')


def find_login_user(username):
    return _find_user('username', username)


def get_user(user_id):
    row = _find_user('id', user_id)
    return row[0] if row else None
