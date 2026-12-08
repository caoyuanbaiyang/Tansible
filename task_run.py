import os
import sys
import re
import json
import time
import uuid
import sqlite3
import threading
import webbrowser
from datetime import datetime

if getattr(sys, 'frozen', False):
    _BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    _BUNDLE_DIR = os.path.dirname(os.path.abspath(__file__))
    BASE_DIR = _BUNDLE_DIR
os.chdir(BASE_DIR)

import yaml
from flask import Flask, render_template, request, jsonify, send_from_directory, abort

try:
    from waitress import serve
except ImportError:
    serve = None

from Tansible import Tansible
import lib.constants as C
from lib.hosts import hosts as HostsResolver


HOST = '127.0.0.1'
PORT = 5002
TEMPLATES_DIR = os.path.join(_BUNDLE_DIR, 'templates')
CONFIG_DIR = os.path.join(BASE_DIR, 'config')
LOG_DIR = os.path.join(BASE_DIR, 'logs')
MODEL_DIR = os.path.join(BASE_DIR, 'model')
MODULE_TEMPLATES_DIR = os.path.join(CONFIG_DIR, 'module_templates')
DB_PATH = os.path.join(LOG_DIR, 'task_run.sqlite3')

DEFAULT_HOSTS_FILE = 'config/hosts.yaml'
DEFAULT_GROUPS_FILE = 'config/groups.yaml'
DEFAULT_ACTION_FILE = 'config/action_generated.yaml'

DISABLED_MODULES = {'BreakPoint', 'GetHostList'}
DISABLED_REASONS = {
    'BreakPoint': '断点模块需要终端输入，Web 页面禁用运行',
    'GetHostList': '引擎保留项，仅在日志中打印主机列表，不参与模块执行',
}

BUILTIN_MODULE_NAMES = [
    'CheckConnect', 'CheckHostname', 'DbPwdModifys', 'SysPwdModify',
    'Tsftp', 'Tsftp1', 'Tshell', 'Tupload', 'Tvsget1', 'shell_invoke',
]

MODULE_TEMPLATES = {
    'CheckConnect': '# 无需配置参数\n',
    'CheckHostname': "cmd: 'echo $(hostname)-$USER'\n",
    'DbPwdModifys': "mntrad:\n  cfg_file: /home/xx/mntrad/application-jdbc.properties\n  instr: 'spring.datasource.password='\n  pwd: 'BlowFish'\naction:\n  - DOWNLOAD\n",
    'SysPwdModify': "current_pwd: '当前密码'\nnew_pwd: '新密码'\naction: checkcur\n",
    'Tsftp': "local_dir: download/Tsftp\nNO_DIR:\n  remote_dir: /home/xx/\n  include: []\n  exclude: [logs, nohup.out]\naction: download\n",
    'Tsftp1': "local_dir: download/Tsftp1\nNO_DIR:\n  remote_dir: /home/xx/*.log\n  exclude: []\naction: download\n",
    'Tshell': "cmd: 'hostname'\ntimeout: 10\n",
    'Tupload': "simple_type: 1\nsource_dir: package\ndest_dir: /root/upload/\nexclude: []\n",
    'Tvsget1': "local_dir: download/Tvsget1\nNO_DIR:\n  remote_dir: /home/sgeapp/\n  exclude: []\n  md5filter: 30000\n",
    'shell_invoke': "cmd: 'hostname'\ntimeout: 10\n",
    'GetHostList': '# 引擎保留项，仅打印主机列表\n',
    'BreakPoint': "name: '断点名称'\n# Web 页面禁用运行\n",
}


def load_module_template(name):
    if os.path.isdir(MODULE_TEMPLATES_DIR):
        for ext in ('.yaml', '.yml'):
            path = os.path.join(MODULE_TEMPLATES_DIR, to_text(name) + ext)
            if os.path.isfile(path):
                try:
                    with open(path, 'r', encoding='utf-8-sig') as f:
                        return f.read(), rel_path(path)
                except Exception:
                    pass
    if name in MODULE_TEMPLATES:
        return MODULE_TEMPLATES[name], 'builtin'
    if os.path.isdir(MODULE_TEMPLATES_DIR):
        for ext in ('.yaml', '.yml'):
            path = os.path.join(MODULE_TEMPLATES_DIR, '_default' + ext)
            if os.path.isfile(path):
                try:
                    with open(path, 'r', encoding='utf-8-sig') as f:
                        return f.read(), rel_path(path)
                except Exception:
                    pass
    return '# 请按 README 配置模块参数\n', 'builtin'


app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=None)
jobs = {}
jobs_lock = threading.Lock()


def api_error(message, code=400):
    return jsonify({'ok': False, 'error': message}), code


def api_ok(**kwargs):
    data = {'ok': True}
    data.update(kwargs)
    return jsonify(data)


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


def db_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(LOG_DIR, exist_ok=True)
    conn = db_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS hosts (
            hostname TEXT PRIMARY KEY,
            ip TEXT,
            username TEXT,
            password TEXT,
            key_filename TEXT,
            passphrase TEXT,
            connect_type TEXT,
            conn_timeout TEXT,
            public_json TEXT,
            raw_json TEXT,
            source_file TEXT,
            loaded_at TEXT
        );
        CREATE TABLE IF NOT EXISTS groups (
            group_name TEXT PRIMARY KEY,
            definition_json TEXT,
            source_file TEXT,
            loaded_at TEXT
        );
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        """
    )
    conn.commit()
    conn.close()


def set_meta(key, value, conn=None):
    own = conn is None
    conn = conn or db_conn()
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, to_text(value)),
    )
    if own:
        conn.commit()
        conn.close()


def get_meta(key, default=''):
    conn = db_conn()
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    conn.close()
    return row['value'] if row else default


def get_status():
    return {
        'hosts_file': get_meta('hosts_file', DEFAULT_HOSTS_FILE),
        'hosts_count': get_meta('hosts_count', '0'),
        'hosts_loaded_at': get_meta('hosts_loaded_at', ''),
        'groups_file': get_meta('groups_file', DEFAULT_GROUPS_FILE),
        'groups_count': get_meta('groups_count', '0'),
        'groups_loaded_at': get_meta('groups_loaded_at', ''),
        'groups_loaded': get_meta('groups_loaded', '0') == '1',
        'startup_error': get_meta('startup_error', ''),
    }


def load_hosts_file(path_value):
    path = resolve_config_path(path_value, 'hosts')
    if not os.path.isfile(path):
        raise ValueError('hosts 文件不存在：{}'.format(path_value))
    with open(path, 'r', encoding='utf-8-sig') as f:
        cfg = yaml.safe_load(f) or {}
    if not isinstance(cfg, dict) or not isinstance(cfg.get('HOST'), dict):
        raise ValueError('hosts 文件格式错误，必须包含 HOST 映射')
    public = cfg.get('PUBLIC') or {}
    if not isinstance(public, dict):
        raise ValueError('hosts 文件的 PUBLIC 必须是映射')

    loaded_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    source = rel_path(path)
    conn = db_conn()
    try:
        conn.execute('DELETE FROM hosts')
        conn.execute('DELETE FROM groups')
        conn.execute(
            "DELETE FROM meta WHERE key IN ('groups_file','groups_count','groups_loaded_at','groups_loaded')"
        )
        for hostname, host_cfg in cfg['HOST'].items():
            host_cfg = host_cfg or {}
            if not isinstance(host_cfg, dict):
                raise ValueError('主机 {} 的配置必须是映射'.format(hostname))
            merged = dict(public)
            merged.update(host_cfg)
            conn.execute(
                """INSERT INTO hosts(
                       hostname, ip, username, password, key_filename, passphrase,
                       connect_type, conn_timeout, public_json, raw_json,
                       source_file, loaded_at
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    to_text(hostname),
                    to_text(merged.get('ip')),
                    to_text(merged.get('username')),
                    to_text(merged.get('password')),
                    to_text(merged.get('key_filename')),
                    to_text(merged.get('passphrase')),
                    to_text(merged.get('connect_type')),
                    to_text(merged.get('conn_timeout')),
                    json.dumps(public, ensure_ascii=False),
                    json.dumps(host_cfg, ensure_ascii=False),
                    source,
                    loaded_at,
                ),
            )
        count = len(cfg['HOST'])
        set_meta('hosts_file', source, conn)
        set_meta('hosts_count', str(count), conn)
        set_meta('hosts_loaded_at', loaded_at, conn)
        set_meta('hosts_public_json', json.dumps(public, ensure_ascii=False), conn)
        set_meta('groups_loaded', '0', conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'count': count, 'source_file': source, 'loaded_at': loaded_at}


def load_groups_file(path_value):
    path = resolve_config_path(path_value, 'groups')
    if not os.path.isfile(path):
        raise ValueError('groups 文件不存在：{}'.format(path_value))
    with open(path, 'r', encoding='utf-8-sig') as f:
        cfg = yaml.safe_load(f) or {}
    if not isinstance(cfg, dict):
        raise ValueError('groups 文件格式错误，必须是映射')

    for name, members in cfg.items():
        if isinstance(members, dict):
            children = members.get('children')
            if not isinstance(children, list):
                raise ValueError('嵌套组 {} 必须包含 children 列表'.format(name))
        elif not isinstance(members, list):
            raise ValueError('群组 {} 的配置必须是列表或包含 children 的映射'.format(name))

    loaded_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    source = rel_path(path)
    conn = db_conn()
    try:
        conn.execute('DELETE FROM groups')
        for name, members in cfg.items():
            conn.execute(
                "INSERT INTO groups(group_name, definition_json, source_file, loaded_at) VALUES(?,?,?,?)",
                (
                    to_text(name),
                    json.dumps(members, ensure_ascii=False),
                    source,
                    loaded_at,
                ),
            )
        count = len(cfg)
        set_meta('groups_file', source, conn)
        set_meta('groups_count', str(count), conn)
        set_meta('groups_loaded_at', loaded_at, conn)
        set_meta('groups_loaded', '1', conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'count': count, 'source_file': source, 'loaded_at': loaded_at}


def row_to_host(row):
    connect_type = to_text(row['connect_type'])
    if connect_type == '1':
        display_type = '密码'
    elif connect_type == '2':
        display_type = '密钥'
    else:
        display_type = connect_type or '未配置'
    return {
        'hostname': row['hostname'],
        'ip': row['ip'],
        'username': row['username'],
        'connect_type': display_type,
        'source_file': row['source_file'],
    }


def search_hosts(keyword='', limit=None, offset=0):
    conn = db_conn()
    where = "1=1"
    params = []
    for term in str(keyword or '').strip().split():
        where += " AND (hostname LIKE ? OR ip LIKE ? OR username LIKE ?)"
        like = '%{}%'.format(term)
        params.extend([like, like, like])
    total = conn.execute("SELECT COUNT(*) FROM hosts WHERE " + where, params).fetchone()[0]
    sql = "SELECT * FROM hosts WHERE " + where + " ORDER BY hostname"
    query_params = list(params)
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        query_params.extend([int(limit), int(offset)])
    rows = conn.execute(sql, query_params).fetchall()
    conn.close()
    return [row_to_host(row) for row in rows], total


def build_hosts_document():
    public_json = get_meta('hosts_public_json', '{}')
    try:
        public = json.loads(public_json) if public_json else {}
    except Exception:
        public = {}
    conn = db_conn()
    rows = conn.execute('SELECT hostname, raw_json FROM hosts ORDER BY hostname').fetchall()
    conn.close()
    hosts_doc = {'PUBLIC': public, 'HOST': {}}
    for row in rows:
        try:
            hosts_doc['HOST'][row['hostname']] = json.loads(row['raw_json']) if row['raw_json'] else {}
        except Exception:
            hosts_doc['HOST'][row['hostname']] = {}
    return hosts_doc


def get_groups():
    conn = db_conn()
    rows = conn.execute('SELECT group_name, definition_json FROM groups ORDER BY group_name').fetchall()
    conn.close()
    if not rows:
        return []
    groups = {}
    for row in rows:
        try:
            groups[row['group_name']] = json.loads(row['definition_json'])
        except Exception:
            groups[row['group_name']] = []
    resolver = HostsResolver(C.log, groups, build_hosts_document())
    result = []
    for name in groups:
        try:
            matched, errors = resolver.get_host_name([name])
            seen = set()
            members = []
            for hostname in matched:
                if hostname not in seen:
                    seen.add(hostname)
                    members.append(hostname)
        except Exception as exc:
            errors = [str(exc)]
            members = []
        result.append({
            'name': name,
            'members': members,
            'count': len(members),
            'errors': errors,
        })
    return result


def discover_modules():
    if getattr(sys, 'frozen', False):
        names = []
        try:
            import pkgutil
            import model
            names = [n for _, n, ispkg in pkgutil.iter_modules(model.__path__)
                     if ispkg and not n.startswith('_')]
        except Exception:
            pass
        return sorted(set(names) or BUILTIN_MODULE_NAMES)
    modules = []
    if not os.path.isdir(MODEL_DIR):
        return modules
    for name in sorted(os.listdir(MODEL_DIR)):
        module_dir = os.path.join(MODEL_DIR, name)
        module_file = os.path.join(module_dir, name + '.py')
        if name.startswith('_') or not os.path.isdir(module_dir):
            continue
        if os.path.isfile(module_file):
            modules.append(name)
    return modules


def get_modules():
    items = []
    for name in discover_modules():
        available = name not in DISABLED_MODULES
        template, template_source = load_module_template(name)
        items.append({
            'name': name,
            'available': available,
            'reason': DISABLED_REASONS.get(name, ''),
            'template': template,
            'template_source': template_source,
        })
    for name in ('GetHostList', 'BreakPoint'):
        template, template_source = load_module_template(name)
        items.append({
            'name': name,
            'available': False,
            'reason': DISABLED_REASONS[name],
            'template': template,
            'template_source': template_source,
        })
    return items


def parse_workers(value):
    try:
        workers = int(value)
    except (TypeError, ValueError):
        raise ValueError('线程数必须是整数')
    if workers < 1 or workers > 100:
        raise ValueError('线程数必须在 1 到 100 之间')
    return workers


def build_action_doc(tasks, workers):
    if not isinstance(tasks, list) or not tasks:
        raise ValueError('至少需要一个任务')
    workers = parse_workers(workers)
    valid_modules = set(discover_modules())
    actions = []

    for index, task in enumerate(tasks, 1):
        if not isinstance(task, dict):
            raise ValueError('第 {} 个任务格式错误'.format(index))
        name = to_text(task.get('name', '')).strip()
        if not name:
            raise ValueError('第 {} 个任务缺少任务名称'.format(index))

        hosts = task.get('hosts') or []
        groups = task.get('groups') or []
        if not isinstance(hosts, list) or not isinstance(groups, list):
            raise ValueError('第 {} 个任务的主机或群组格式错误'.format(index))
        action_hosts = []
        for item in hosts + groups:
            host_name = to_text(item).strip()
            if host_name and host_name not in action_hosts:
                action_hosts.append(host_name)
        if not action_hosts:
            raise ValueError('第 {} 个任务未选择主机或群组'.format(index))
        if 'ALL' in action_hosts:
            action_hosts = 'ALL'

        module = to_text(task.get('module', '')).strip()
        if not module:
            raise ValueError('第 {} 个任务未选择模块'.format(index))
        if module in DISABLED_MODULES:
            raise ValueError('模块 {} 已禁用：{}'.format(module, DISABLED_REASONS[module]))
        if module not in valid_modules:
            raise ValueError('未知模块：{}'.format(module))

        config_text = to_text(task.get('config_text', ''))
        if config_text.strip():
            try:
                params = yaml.safe_load(config_text)
            except yaml.YAMLError as exc:
                raise ValueError('第 {} 个任务的模块配置 YAML 错误：{}'.format(index, exc))
            if params is None:
                params = {}
        else:
            params = {}
        if not isinstance(params, dict):
            raise ValueError('第 {} 个任务的模块配置必须是 YAML 映射'.format(index))

        actions.append({
            'hosts': action_hosts,
            'tasks': [{'name': name, module: params}],
        })

    return {'PUBLIC': {'max_workers': workers}, 'ACTION': actions}


def dump_action_yaml(action_doc, path):
    with open(path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(action_doc, f, allow_unicode=True, sort_keys=False)
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def save_action(action_doc, path_value, overwrite):
    path = resolve_project_path(path_value)
    if os.path.exists(path) and not overwrite:
        raise ValueError('文件已存在，请勾选确认覆盖后再保存')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = dump_action_yaml(action_doc, path)
    return rel_path(path), text


def safe_results(results):
    safe = []
    for item in results or []:
        row = {}
        for key, value in item.items():
            if isinstance(value, (str, int, float, bool, type(None))):
                row[to_text(key)] = value
            else:
                row[to_text(key)] = to_text(value)
        row.setdefault('msg', '')
        safe.append(row)
    return safe


def run_job_worker(job_id, action_path, workers):
    with jobs_lock:
        job = jobs[job_id]
    start = time.time()
    try:
        hosts_file = get_meta('hosts_file', DEFAULT_HOSTS_FILE)
        if get_meta('groups_loaded', '0') == '1':
            groups_file = get_meta('groups_file', DEFAULT_GROUPS_FILE)
        else:
            groups_file = DEFAULT_GROUPS_FILE

        with jobs_lock:
            job['message'] = '正在初始化 Tansible...'

        runner = Tansible(
            actions_file=action_path,
            hosts_file=hosts_file,
            groups_file=groups_file,
            max_workers=workers,
        )
        with jobs_lock:
            job['message'] = '正在执行任务...'
        runner.action_func()

        results = safe_results(runner.result)
        report_path = ''
        try:
            runner.dump_result_to_html(hosts_file, groups_file, action_path, show=False)
            report_file = os.path.join(LOG_DIR, 'tansible' + C.formatted_time + '.result.html')
            if os.path.isfile(report_file):
                report_path = rel_path(report_file)
        except Exception as exc:
            with jobs_lock:
                job['report_error'] = str(exc)

        with jobs_lock:
            job.update({
                'status': 'finished',
                'results': results,
                'message': '执行完成',
                'elapsed': round(time.time() - start, 2),
                'report_path': report_path,
                'hosts_file': hosts_file,
                'groups_file': groups_file,
            })
    except Exception as exc:
        with jobs_lock:
            job.update({
                'status': 'failed',
                'error': str(exc),
                'message': '执行失败',
                'elapsed': round(time.time() - start, 2),
            })


def start_job(tasks, workers, mode):
    action_doc = build_action_doc(tasks, workers)
    workers = parse_workers(workers)
    job_id = 'job_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:6]
    action_path = os.path.join(LOG_DIR, 'task_run_action_' + job_id + '.yaml')
    dump_action_yaml(action_doc, action_path)
    job = {
        'id': job_id,
        'status': 'running',
        'message': '任务已提交',
        'mode': mode,
        'workers': workers,
        'results': [],
        'error': '',
        'elapsed': 0,
        'report_path': '',
        'action_path': rel_path(action_path),
        'hosts_file': '',
        'groups_file': '',
    }
    with jobs_lock:
        jobs[job_id] = job
    thread = threading.Thread(target=run_job_worker, args=(job_id, action_path, workers), daemon=True)
    thread.start()
    return job_id


@app.route('/task_assets/<path:filename>')
def task_assets(filename):
    if filename not in ('task_run.css', 'task_run.js'):
        abort(404)
    return send_from_directory(TEMPLATES_DIR, filename)


@app.route('/task_report/<path:filename>')
def task_report(filename):
    if not re.fullmatch(r'tansible[0-9-]+\.result\.html', filename or ''):
        abort(404)
    return send_from_directory(LOG_DIR, filename, as_attachment=True)


@app.route('/')
def config_page():
    return render_template(
        'task_run_config.html',
        init={
            'status': get_status(),
            'default_hosts_file': DEFAULT_HOSTS_FILE,
            'default_groups_file': DEFAULT_GROUPS_FILE,
            'default_action_file': DEFAULT_ACTION_FILE,
        },
    )


@app.route('/hosts')
def hosts_page():
    return render_template(
        'task_run_hosts.html',
        init={'status': get_status(), 'task_id': request.args.get('task_id', '')},
    )


@app.route('/result/<job_id>')
def result_page(job_id):
    return render_template('task_run_result.html', init={'job_id': job_id})


@app.route('/api/config')
def api_config():
    return api_ok(status=get_status(), modules=get_modules())


@app.route('/api/hosts/load', methods=['POST'])
def api_hosts_load():
    data = request.get_json(silent=True) or {}
    try:
        result = load_hosts_file(data.get('path') or DEFAULT_HOSTS_FILE)
        return api_ok(**result, status=get_status())
    except Exception as exc:
        return api_error(str(exc))


@app.route('/api/groups/load', methods=['POST'])
def api_groups_load():
    data = request.get_json(silent=True) or {}
    try:
        result = load_groups_file(data.get('path') or DEFAULT_GROUPS_FILE)
        return api_ok(**result, status=get_status())
    except Exception as exc:
        return api_error(str(exc))


@app.route('/api/hosts/search')
def api_hosts_search():
    try:
        keyword = request.args.get('q', '')
        page = int(request.args.get('page', '1') or 1)
        page_size = int(request.args.get('page_size', '200') or 200)
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 200
        offset = (page - 1) * page_size
        hosts, total = search_hosts(keyword, limit=page_size, offset=offset)
        pages = max(1, (total + page_size - 1) // page_size)
        return api_ok(hosts=hosts, total=total, page=page, page_size=page_size, pages=pages)
    except Exception as exc:
        return api_error(str(exc))


@app.route('/api/groups')
def api_groups():
    try:
        return api_ok(groups=get_groups(), status=get_status())
    except Exception as exc:
        return api_error(str(exc))


@app.route('/api/modules')
def api_modules():
    return api_ok(modules=get_modules())


@app.route('/api/action/save', methods=['POST'])
def api_action_save():
    data = request.get_json(silent=True) or {}
    try:
        action_doc = build_action_doc(data.get('tasks'), data.get('workers'))
        path, text = save_action(
            action_doc,
            data.get('path') or DEFAULT_ACTION_FILE,
            bool(data.get('overwrite')),
        )
        return api_ok(path=path, yaml_text=text)
    except Exception as exc:
        return api_error(str(exc))


@app.route('/api/tasks/run', methods=['POST'])
def api_tasks_run():
    data = request.get_json(silent=True) or {}
    try:
        job_id = start_job(
            data.get('tasks'),
            data.get('workers'),
            data.get('mode', 'single'),
        )
        return api_ok(job_id=job_id, result_url='/result/' + job_id)
    except Exception as exc:
        return api_error(str(exc))


@app.route('/api/jobs/<job_id>')
def api_job(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return api_error('未找到任务 {}，服务重启后无法恢复历史任务'.format(job_id), 404)
    with jobs_lock:
        return api_ok(job=dict(job))


def bootstrap():
    init_db()
    try:
        default_path = resolve_config_path(DEFAULT_HOSTS_FILE, 'hosts')
        load_hosts_file(rel_path(default_path))
    except Exception as exc:
        set_meta('startup_error', '默认 hosts 加载失败：{}'.format(exc))


def open_browser():
    webbrowser.open_new('http://{}:{}/'.format(HOST, PORT))


bootstrap()

if __name__ == '__main__':
    threading.Timer(1, open_browser).start()
    if serve:
        serve(app, host=HOST, port=PORT)
    else:
        app.run(host=HOST, port=PORT, debug=False)
