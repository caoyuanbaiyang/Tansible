"""后台作业执行、结果与报告。"""
import os
import threading
import time
import uuid
from datetime import datetime

import lib.constants as C
from Tansible import Tansible

from .action import build_action_doc, dump_action_yaml, parse_workers, write_temp_action
from .core import (
    DEFAULT_GROUPS_FILE, DEFAULT_HOSTS_FILE, LOG_DIR, rel_path, resolve_config_path, to_text,
)
from .store import get_meta, init_db, load_hosts_file, set_meta

jobs = {}
jobs_lock = threading.Lock()


def safe_results(results):
    safe = []
    for item in results or []:
        row = {}
        for key, value in item.items():
            row[to_text(key)] = value if isinstance(value, (str, int, float, bool, type(None))) else to_text(value)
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
    action_path = write_temp_action(action_doc, job_id)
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


def start_legacy_job(hosts_file, groups_file, action_file, workers):
    """原 app.py 的同步执行改走作业机制，结果页统一。"""
    workers = parse_workers(workers)
    job_id = 'job_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:6]
    job = {
        'id': job_id,
        'status': 'running',
        'message': '正在初始化 Tansible...',
        'mode': 'legacy',
        'workers': workers,
        'results': [],
        'error': '',
        'elapsed': 0,
        'report_path': '',
        'action_path': rel_path(action_file) if os.path.isfile(action_file) else action_file,
        'hosts_file': hosts_file,
        'groups_file': groups_file,
    }
    with jobs_lock:
        jobs[job_id] = job
    thread = threading.Thread(
        target=_legacy_worker,
        args=(job_id, hosts_file, groups_file, action_file, workers),
        daemon=True,
    )
    thread.start()
    return job_id


def _legacy_worker(job_id, hosts_file, groups_file, action_file, workers):
    with jobs_lock:
        job = jobs[job_id]
    start = time.time()
    try:
        runner = Tansible(
            actions_file=action_file,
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
            runner.dump_result_to_html(hosts_file, groups_file, action_file, show=False)
            report_file = os.path.join(LOG_DIR, 'tansible' + C.formatted_time + '.result.html')
            if os.path.isfile(report_file):
                report_path = rel_path(report_file)
        except Exception:
            pass
        with jobs_lock:
            job.update({
                'status': 'finished',
                'results': results,
                'message': '执行完成',
                'elapsed': round(time.time() - start, 2),
                'report_path': report_path,
            })
    except Exception as exc:
        with jobs_lock:
            job.update({
                'status': 'failed',
                'error': str(exc),
                'message': '执行失败',
                'elapsed': round(time.time() - start, 2),
            })


def bootstrap():
    init_db()
    try:
        default_path = resolve_config_path(DEFAULT_HOSTS_FILE, 'hosts')
        load_hosts_file(rel_path(default_path))
        set_meta('startup_error', '')
    except Exception as exc:
        set_meta('startup_error', '默认 hosts 加载失败：{}'.format(exc))
