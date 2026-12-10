import os
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parent


def load_local_config():
    # 读取后端目录的本地配置，供启动和数据库连接函数使用。
    load_dotenv(BACKEND_DIR / '.env', encoding='utf-8-sig', interpolate=False)


def required_setting(name):
    value = os.environ.get(name, '')
    if not value.strip():
        raise ValueError(f'请在 backend/.env 设置 {name}')
    return value


def port_setting(name, default):
    value = os.environ.get(name, str(default))
    if not value.isdecimal() or not 1 <= int(value) <= 65535:
        raise ValueError(f'{name} 必须是 1 到 65535 之间的端口')
    return int(value)
