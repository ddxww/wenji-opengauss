import os
import re
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from zipfile import ZipFile

import jpype

from .config import BACKEND_DIR, load_local_config, port_setting, required_setting


_jvm_lock = Lock()


def _local_file(name, optional=False):
    value = os.environ.get(name) if optional else required_setting(name)
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        path = BACKEND_DIR / path
    if not path.is_file():
        raise ValueError(f'{name} 指向的文件不存在')
    return str(path.resolve())


def _driver():
    # 首次连库时通过 JPype 启动 JVM 并加载 openGauss JDBC 驱动。
    with _jvm_lock:
        if not jpype.isJVMStarted():
            jar = _local_file('WENJI_JDBC_JAR')
            jvm = _local_file('WENJI_JVM_DLL', optional=True)
            jpype.startJVM(jvmpath=jvm, classpath=[jar], convertStrings=True)
    return jpype.JClass('org.opengauss.Driver')()


def database_name():
    return os.environ.get('WENJI_DB_NAME', 'wenji')


def database_schema():
    schema = os.environ.get('WENJI_DB_SCHEMA', 'public')
    if not re.fullmatch(r'[a-z_][a-z0-9_]{0,62}', schema):
        raise ValueError('WENJI_DB_SCHEMA 须为小写的 SQL 标识符')
    return schema


@contextmanager
def connect():
    # 根据配置建立 JDBC 连接，在调用方用完后关闭连接。
    load_local_config()
    host = required_setting('WENJI_DB_HOST')
    user = required_setting('WENJI_DB_USER')
    password = required_setting('WENJI_DB_PASSWORD')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', host):
        raise ValueError('WENJI_DB_HOST 须为 DNS 名称或 IPv4 地址')
    name = database_name()
    if not re.fullmatch(r'[a-z_][a-z0-9_]{0,62}', name):
        raise ValueError('WENJI_DB_NAME 须为小写的 SQL 标识符')
    port = port_setting('WENJI_DB_PORT', 26000)
    sslmode = os.environ.get('WENJI_DB_SSLMODE', 'prefer')
    if sslmode not in {'disable', 'allow', 'prefer', 'require', 'verify-ca', 'verify-full'}:
        raise ValueError('WENJI_DB_SSLMODE 不是有效的 JDBC TLS 模式')
    ca_file = _local_file('WENJI_DB_SSLROOTCERT', optional=True)
    driver = _driver()
    settings = jpype.JClass('java.util.Properties')()
    settings.setProperty('user', user)
    settings.setProperty('password', password)
    settings.setProperty('connectTimeout', '6')
    settings.setProperty('socketTimeout', '15')
    settings.setProperty('sslmode', sslmode)
    if ca_file:
        settings.setProperty('sslrootcert', ca_file)
    url = f'jdbc:opengauss://{host}:{port}/{name}'
    connection = driver.connect(url, settings)
    if connection is None:
        raise RuntimeError('openGauss JDBC 驱动未接受连接地址')
    try:
        yield connection
    finally:
        connection.close()


def jdbc_version():
    _driver()
    jar = _local_file('WENJI_JDBC_JAR')
    metadata = 'META-INF/maven/org.opengauss/opengauss-jdbc/pom.properties'
    with ZipFile(jar) as artifact:
        if metadata in artifact.namelist():
            for line in artifact.read(metadata).decode('utf-8').splitlines():
                if line.startswith('version='):
                    return line.removeprefix('version=')
    raise ValueError('JDBC 包缺少 openGauss Maven 版本信息，请检查是否使用 -og.jar')
