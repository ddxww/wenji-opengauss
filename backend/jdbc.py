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
    with prepared(db, sql, params) as statement, closing(statement.executeQuery()) as rows:
        yield rows


@lru_cache(maxsize=2)
def business_statements(group):
    path = Path(__file__).resolve().parents[1] / 'sql' / 'queries' / f'personal_{group}.sql'
    return dict(re.findall(r'^PREPARE (\w+) \([^;]+?\) AS\n([^;]+);',
                           path.read_text(encoding='utf-8'), re.MULTILINE))


def business_query(db, group, name, *values):
    sql = business_statements(group)[f'wenji_{name}']
    # The checked-in SQL also runs as PREPARE in DBeaver. JDBC binds each occurrence.
    params = [values[int(number) - 1] for number in re.findall(r'\$(\d+)', sql)]
    sql = re.sub(r'\$\d+', '?', sql).replace('public.', f'"{database_schema()}".')
    return query(db, sql, params)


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
