import argparse
import json
import sys
from contextlib import closing
from importlib.metadata import version
from uuid import uuid4

import jpype

from .config import load_local_config
from .db import connect, database_name, database_schema, jdbc_version


def server_information(connection):
    with closing(connection.createStatement()) as statement:
        with closing(statement.executeQuery('SELECT current_database(), version()')) as rows:
            if not rows.next():
                raise RuntimeError('服务器没有返回版本信息')
            return {'database': rows.getString(1), 'server_version': rows.getString(2)}


def verify_write_and_read():
    # 提交测试表中的数据，用独立连接读回，最后删除本次创建的测试表。
    suffix = uuid4().hex
    table = f'"{database_schema()}"."wenji_probe_{suffix}"'
    payload = f'问迹读写测试 {suffix}'

    with connect() as writer:
        writer.setAutoCommit(False)
        try:
            with closing(writer.createStatement()) as ddl:
                ddl.executeUpdate(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
            with closing(writer.prepareStatement(f'INSERT INTO {table} (id, payload) VALUES (?, ?)')) as insert:
                insert.setInt(1, 1)
                insert.setString(2, payload)
                if insert.executeUpdate() != 1:
                    raise RuntimeError('预期插入 1 行')
            writer.commit()
        except Exception:
            writer.rollback()
            raise

    try:
        with connect() as reader:
            with closing(reader.prepareStatement(f'SELECT payload FROM {table} WHERE id = ?')) as query:
                query.setInt(1, 1)
                with closing(query.executeQuery()) as rows:
                    if not rows.next() or rows.getString(1) != payload:
                        raise RuntimeError('用新连接读回的值和写入内容不一致')
    finally:
        try:
            with connect() as cleaner, closing(cleaner.createStatement()) as ddl:
                ddl.executeUpdate(f'DROP TABLE {table}')
        except Exception:
            print(f'测试表清理失败，请在 wenji 核对并删除本次创建的表 {table}', file=sys.stderr)
            raise

    return {'rows_written': 1, 'rows_read_on_new_connection': 1, 'test_table_removed': True}


def main():
    load_local_config()
    parser = argparse.ArgumentParser(description='验证问迹后端到云端 wenji 的连接')
    parser.add_argument('--driver-only', action='store_true', help='只核对本机框架和 JDBC 驱动版本')
    parser.add_argument('--write', action='store_true', help='提交一条测试数据，用新连接核对，然后清理测试表')
    args = parser.parse_args()
    if args.driver_only and args.write:
        parser.error('--driver-only 和 --write 不能同时使用')

    try:
        report = {'python': sys.version.split()[0], 'flask': version('Flask'),
                  'jpype': version('JPype1')}
        if args.driver_only:
            report['openGauss_JDBC'] = jdbc_version()
        else:
            with connect() as connection:
                report.update(server_information(connection))
                report['openGauss_JDBC'] = jdbc_version()
                report['jdbc_internal_version'] = connection.getMetaData().getDriverVersion()
            if args.write:
                if database_name() != 'wenji' or report['database'] != 'wenji':
                    raise ValueError('写入测试只允许在 wenji 项目库执行')
                report.update(verify_write_and_read())
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (ValueError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    except SystemError:
        print('JVM 启动失败，请使用英文路径的 Python 虚拟环境及配置的 64 位 Java。', file=sys.stderr)
        return 1
    except jpype.JException as error:
        sql_state = getattr(error, 'getSQLState', lambda: None)()
        hints = {
            '28P01': '数据库拒绝认证，请核对数据库登录名和密码。',
            '28000': '数据库拒绝连接认证，请检查账号、来源权限和 TLS 配置。',
            '3D000': '数据库 wenji 不存在，请核对项目库是否已经创建。',
            '42501': '账号权限不足，请核对 wenji 的连接或测试 schema 的建表权限。',
        }
        hint = hints.get(sql_state, '请核对后端到云库的连接、TLS 配置或测试 schema。')
        print(f'openGauss 验证失败（SQLSTATE {sql_state or "不可用"}）。{hint}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    raise SystemExit(main())
