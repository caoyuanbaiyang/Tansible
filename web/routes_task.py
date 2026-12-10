"""图形化任务配置的页面与 API 路由。"""
import re

from flask import Blueprint, abort, render_template, request, send_from_directory

from . import api_error, api_ok
from .action import build_action_doc, save_action
from .core import (
    DEFAULT_ACTION_FILE, DEFAULT_GROUPS_FILE, DEFAULT_HOSTS_FILE,
    LOG_DIR,
)
from .modules import get_modules
from .runner import jobs, jobs_lock, start_job
from .store import (
    get_groups, get_status, load_groups_file, load_hosts_file, search_hosts,
)

bp = Blueprint('task', __name__)


@bp.route('/task_report/<path:filename>')
def task_report(filename):
    if not re.fullmatch(r'tansible[0-9-]+\.result\.html', filename or ''):
        abort(404)
    return send_from_directory(LOG_DIR, filename, as_attachment=True)


@bp.route('/')
def config_page():
    return render_template(
        'task_config.html',
        init={
            'status': get_status(),
            'default_hosts_file': DEFAULT_HOSTS_FILE,
            'default_groups_file': DEFAULT_GROUPS_FILE,
            'default_action_file': DEFAULT_ACTION_FILE,
        },
    )


@bp.route('/hosts')
def hosts_page():
    return render_template(
        'task_hosts.html',
        init={'status': get_status(), 'task_id': request.args.get('task_id', '')},
    )


@bp.route('/api/config')
def api_config():
    return api_ok(status=get_status(), modules=get_modules())


@bp.route('/api/hosts/load', methods=['POST'])
def api_hosts_load():
    data = request.get_json(silent=True) or {}
    try:
        result = load_hosts_file(data.get('path') or DEFAULT_HOSTS_FILE)
        return api_ok(**result, status=get_status())
    except Exception as exc:
        return api_error(str(exc))


@bp.route('/api/groups/load', methods=['POST'])
def api_groups_load():
    data = request.get_json(silent=True) or {}
    try:
        result = load_groups_file(data.get('path') or DEFAULT_GROUPS_FILE)
        return api_ok(**result, status=get_status())
    except Exception as exc:
        return api_error(str(exc))


@bp.route('/api/hosts/search')
def api_hosts_search():
    try:
        keyword = request.args.get('q', '')
        page = int(request.args.get('page', '1') or 1)
        page_size = int(request.args.get('page_size', '100') or 100)
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 100
        offset = (page - 1) * page_size
        hosts, total = search_hosts(keyword, limit=page_size, offset=offset)
        pages = max(1, (total + page_size - 1) // page_size)
        return api_ok(hosts=hosts, total=total, page=page, page_size=page_size, pages=pages)
    except Exception as exc:
        return api_error(str(exc))


@bp.route('/api/groups')
def api_groups():
    try:
        return api_ok(groups=get_groups(), status=get_status())
    except Exception as exc:
        return api_error(str(exc))


@bp.route('/api/modules')
def api_modules():
    return api_ok(modules=get_modules())


@bp.route('/api/action/save', methods=['POST'])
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


@bp.route('/api/tasks/run', methods=['POST'])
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


@bp.route('/api/jobs/<job_id>')
def api_job(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return api_error('未找到任务 {}，服务重启后无法恢复历史任务'.format(job_id), 404)
    with jobs_lock:
        return api_ok(job=dict(job))
