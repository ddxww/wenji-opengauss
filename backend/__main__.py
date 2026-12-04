import argparse
import os

from .app import create_app
from .config import load_local_config, port_setting


def main():
    load_local_config()
    parser = argparse.ArgumentParser(description='启动问迹 Flask 联调服务')
    parser.add_argument('--host', default=os.environ.get('WENJI_API_HOST', '127.0.0.1'))
    parser.add_argument('--port', type=int, default=port_setting('WENJI_API_PORT', 5000))
    args = parser.parse_args()
    create_app().run(host=args.host, port=args.port, debug=False, use_reloader=False)


if __name__ == '__main__':
    main()
