"""Tansible Web 应用包。app.py 只负责启动，业务逻辑按职责拆分在此包内。"""
from flask import Flask, jsonify

from .core import TEMPLATES_DIR, STATIC_DIR, load_settings


def create_app():
    app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR, static_url_path='/static')
    app.config['TANSIBLE_SETTINGS'] = load_settings()
    app.secret_key = 'tansible_web_secret_key'

    from .routes_legacy import bp as legacy_bp
    from .routes_task import bp as task_bp
    app.register_blueprint(legacy_bp)
    app.register_blueprint(task_bp)

    from .runner import bootstrap
    bootstrap()
    return app


def api_ok(**kwargs):
    data = {'ok': True}
    data.update(kwargs)
    return jsonify(data)


def api_error(message, code=400):
    return jsonify({'ok': False, 'error': message}), code
