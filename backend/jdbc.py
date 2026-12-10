import re
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import jpype

from .db import connect, database_schema


CHINA_TIME = timezone(timedelta(hours=8))


def table(name):
    return f'"{database_schema()}".{name}'


@contextmanager
def transaction(*, snapshot=False):
    # 列表查询可以选用同一快照对齐总数和当前页。写入成功后统一提交，出错时回滚。
    with connect() as db:
        isolation = jpype.JClass('java.sql.Connection')
        db.setTransactionIsolation(isolation.TRANSACTION_REPEATABLE_READ if snapshot else isolation.TRANSACTION_READ_COMMITTED)
        db.setAutoCommit(False)
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise


@contextmanager
def prepared(db, sql, params):
    # 把参数绑定到 JDBC 的问号占位符，按值类型选择对应的绑定方法。
    with closing(db.prepareStatement(sql)) as statement:
        for index, value in enumerate(params, 1):
            if value is None:
                statement.setObject(index, None)
            elif isinstance(value, bool):
                statement.setBoolean(index, value)
            elif isinstance(value, int):
                # ResultSet.getInt/getLong returns a JPype integer subclass.
                number = int(value)
                if -(2**31) <= number < 2**31:
                    statement.setInt(index, number)
                else:
                    statement.setLong(index, number)
            else:
                statement.setString(index, value)
        yield statement


@contextmanager
def query(db, sql, params=()):
    # 将查询结果集交给调用方读取，退出上下文时关闭结果集和语句。
    with prepared(db, sql, params) as statement, closing(statement.executeQuery()) as rows:
        yield rows


@lru_cache(maxsize=4)
def sql_file_statements(filename):
    # 拆开交接文件中的语句，每条语句仍使用原文件的参数顺序。
    path = Path(__file__).resolve().parents[1] / 'sql' / 'queries' / filename
    sql = '\n'.join(line for line in path.read_text(encoding='utf-8').splitlines()
                    if not line.lstrip().startswith('--'))
    return tuple(part.strip() for part in sql.split(';') if part.strip())


def schema_sql(sql):
    return sql.replace('public.', f'"{database_schema()}".')


@lru_cache(maxsize=2)
def business_statements(group):
    path = Path(__file__).resolve().parents[1] / 'sql' / 'queries' / f'personal_{group}.sql'
    return dict(re.findall(r'^PREPARE (\w+) \([^;]+?\) AS\n([^;]+);',
                           path.read_text(encoding='utf-8'), re.MULTILINE))


def business_query(db, group, name, *values):
    # 从 SQL 文件读取指定语句，把每次出现的 $编号 转成 JDBC 占位符并对应绑定参数。
    sql = business_statements(group)[f'wenji_{name}']
    # The checked-in SQL also runs as PREPARE in DBeaver. JDBC binds each occurrence.
    params = [values[int(number) - 1] for number in re.findall(r'\$(\d+)', sql)]
    return query(db, schema_sql(re.sub(r'\$\d+', '?', sql)), params)


def execute(db, sql, params=()):
    with prepared(db, sql, params) as statement:
        return statement.executeUpdate()


def count(db, sql, params=()):
    with query(db, sql, params) as rows:
        if not rows.next():
            raise RuntimeError('计数查询没有返回结果')
        return rows.getLong(1)


def timestamp(rows, column):
    value = rows.getTimestamp(column)
    if value is None:
        return None
    instant = value.toInstant()
    date = datetime.fromtimestamp(instant.getEpochSecond(), tz=CHINA_TIME)
    date += timedelta(microseconds=instant.getNano() // 1000)
    return date.isoformat(timespec='microseconds' if date.microsecond else 'seconds')
