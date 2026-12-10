"""原 app.py 页面路由 + 统一结果页。"""
from flask import Blueprint, jsonify, render_template, request, session

from . import api_error, api_ok
from .core import DEFAULT_ACTION_FILE, DEFAULT_GROUPS_FILE, DEFAULT_HOSTS_FILE
from .legacy import args_check, get_directory_tree, get_file_content
from .runner import jobs, jobs_lock, start_legacy_job
from .store import get_status

bp = Blueprint('legacy', __name__)


@bp.route('/legacy', methods=['GET', 'POST'])
def legacy_index():
    if request.method == 'POST':
        host_file_path = request.form.get('host_file_path', DEFAULT_HOSTS_FILE)
        group_file_path = request.form.get('group_file_path', DEFAULT_GROUPS_FILE)
        action_file_path = request.form.get('action_file_path', DEFAULT_ACTION_FILE)
        max_workers = request.form.get('max_workers')

        session['host_file_path'] = host_file_path
        session['group_file_path'] = group_file_path
        session['action_file_path'] = action_file_path
        session['max_workers'] = max_workers

        max_workers = int(max_workers) if max_workers else 1
        error_messages = args_check(action_file_path, host_file_path, group_file_path, max_workers)
        if any(error_messages.values()):
            session['error_messages'] = error_messages
            return render_template('legacy_config.html', **_template_data(
                host_file_path, group_file_path, action_file_path, max_workers, error_messages
            ))
        try:
            job_id = start_legacy_job(host_file_path, group_file_path, action_file_path, max_workers)
            return _result_page(job_id)
        except Exception as exc:
            return render_template('result.html', init={
                'job': {
                    'id': '', 'status': 'failed', 'message': '任务提交失败',
                    'error': 'Tansible 任务执行失败，错误信息：{}'.format(exc),
                    'results': [], 'elapsed': 0, 'report_path': '',
                },
                'inline': True,
            })

    session.pop('error_messages', None)
    return render_template('legacy_config.html', **_template_data(
        session.get('host_file_path', DEFAULT_HOSTS_FILE),
        session.get('group_file_path', DEFAULT_GROUPS_FILE),
        session.get('action_file_path', DEFAULT_ACTION_FILE),
        session.get('max_workers', 1),
        {},
    ))


def _template_data(host, group, action, workers, errors):
    return {
        'default_hosts_file': DEFAULT_HOSTS_FILE,
        'default_action_file': DEFAULT_ACTION_FILE,
        'default_groups_file': DEFAULT_GROUPS_FILE,
        'host_file_path': host,
        'group_file_path': group,
        'action_file_path': action,
        'max_workers': workers,
        'error_messages': errors,
    }


@bp.route('/result/<job_id>')
def result_page(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return render_template('result.html', init={
            'job': {
                'id': job_id, 'status': 'failed', 'message': '未找到任务',
                'error': '未找到任务 {}，服务重启后无法恢复历史任务'.format(job_id),
                'results': [], 'elapsed': 0, 'report_path': '',
            },
            'inline': True,
        })
    return _result_page(job_id)


def _result_page(job_id):
    return render_template('result.html', init={'job_id': job_id, 'inline': False})


@bp.route('/get_config_tree', methods=['GET'])
def get_config_tree():
    return jsonify(get_directory_tree('.'))


@bp.route('/get_file_content', methods=['GET'])
def api_get_file_content():
    file_path = request.args.get('path', '')
    try:
        return get_file_content(file_path), 200, {'Content-Type': 'text/plain; charset=utf-8'}
    except (ValueError, PermissionError, FileNotFoundError) as exc:
        code = 403 if isinstance(exc, PermissionError) else (404 if isinstance(exc, FileNotFoundError) else 400)
        return jsonify({'error': str(exc)}), code
    except UnicodeDecodeError:
        return jsonify({'error': 'File encoding error: not a text file'}), 400
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500
