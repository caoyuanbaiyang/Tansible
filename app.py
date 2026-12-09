"""Tansible Web 统一入口。

业务逻辑位于 web/ 包，运行配置来自同级 app_config.json（端口可改）。
源码运行：python app.py
打包运行：Tansible_web.exe（同级放置 app_config.json）
"""
import threading
import webbrowser

from web import create_app
from web.core import load_settings

app = create_app()


def open_browser(host, port):
    webbrowser.open_new('http://{}:{}/'.format(host, port))


if __name__ == '__main__':
    settings = load_settings()
    host = settings['host']
    port = settings['port']
    if settings['open_browser']:
        threading.Timer(1, open_browser, [host, port]).start()
    try:
        from waitress import serve
        serve(app, host=host, port=port)
    except ImportError:
        app.run(host=host, port=port, debug=False)
