"""路径定位、配置加载与公共工具。

源码运行时以本文件所在项目目录为基准；PyInstaller 打包后以 exe 所在目录为基准，
内置资源（templates/static）从 _MEIPASS 读取。端口等运行配置来自同级 app_config.json。
"""
import json
import os
import sys

if getattr(sys, 'frozen', False):
    BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    BUNDLE_DIR = BASE_DIR

os.chdir(BASE_DIR)

TEMPLATES_DIR = os.path.join(BUNDLE_DIR, 'templates')
STATIC_DIR = os.path.join(BUNDLE_DIR, 'static')
CONFIG_DIR = os.path.join(BASE_DIR, 'config')
LOG_DIR = os.path.join(BASE_DIR, 'logs')
MODEL_DIR = os.path.join(BASE_DIR, 'model')
MODULE_TEMPLATES_DIR = os.path.join(CONFIG_DIR, 'module_templates')
DB_PATH = os.path.join(LOG_DIR, 'task_run.sqlite3')
CONFIG_FILE = os.path.join(BASE_DIR, 'app_config.json')

DEFAULT_HOSTS_FILE = 'config/hosts.yaml'
DEFAULT_GROUPS_FILE = 'config/groups.yaml'
DEFAULT_ACTION_FILE = 'config/action_generated.yaml'

DEFAULT_SETTINGS = {
    'host': '127.0.0.1',
    'port': 5002,
    'open_browser': True,
    'home_page': 'task',
}


def load_settings():
    """从 app_config.json 读取运行配置，缺项用默认值补齐。"""
    settings = dict(DEFAULT_SETTINGS)
    if os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8-sig') as f:
                data = json.load(f)
            if isinstance(data, dict):
                for key in settings:
                    if key in data:
                        settings[key] = data[key]
        except Exception:
            pass
    try:
        settings['port'] = int(settings['port'])
    except (TypeError, ValueError):
        settings['port'] = DEFAULT_SETTINGS['port']
    settings['open_browser'] = bool(settings['open_browser'])
    home = str(settings.get('home_page') or 'task').lower()
    settings['home_page'] = home if home in ('task', 'legacy') else 'task'
    return settings


def to_text(value):
    if value is None:
        return ''
    return str(value)


def rel_path(path):
    return os.path.relpath(path, BASE_DIR).replace('\\', '/')


def resolve_project_path(value, require_yaml=True):
    if not value or not str(value).strip():
        raise ValueError('路径不能为空')
    raw = str(value).strip()
    path = raw if os.path.isabs(raw) else os.path.join(BASE_DIR, raw)
    path = os.path.abspath(path)
    base = os.path.abspath(BASE_DIR)
    if path != base and not path.startswith(base + os.sep):
        raise ValueError('路径超出项目目录，已拒绝访问')
    if require_yaml and os.path.splitext(path)[1].lower() not in ('.yaml', '.yml'):
        raise ValueError('仅支持 .yaml 或 .yml 文件')
    return path


def resolve_config_path(value, label):
    path = resolve_project_path(value, require_yaml=False)
    if os.path.splitext(path)[1].lower() not in ('', '.yaml', '.yml'):
        raise ValueError('{} 仅支持 .yaml、.yml 或无扩展名文件'.format(label))
    if os.path.isfile(path):
        return path
    root = os.path.splitext(path)[0]
    for candidate in (root + '.yaml', root + '.yml', root):
        if os.path.isfile(candidate):
            return candidate
    raise ValueError('{} 文件不存在：{}，已尝试 .yaml、.yml 和无扩展名'.format(label, value))
