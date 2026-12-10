"""action YAML 的构建、校验与保存。"""
import os

import yaml

from .core import DEFAULT_ACTION_FILE, LOG_DIR, rel_path, resolve_project_path, to_text
from .modules import DISABLED_MODULES, DISABLED_REASONS, discover_modules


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

        operations = task.get('operations')
        if not isinstance(operations, list) or not operations:
            # 兼容旧版草稿：没有 operations 时把任务本身当成一个操作
            legacy = {
                'name': task.get('name', ''),
                'module': task.get('module', ''),
                'config_text': task.get('config_text', ''),
            }
            operations = [legacy] if any(to_text(v).strip() for v in legacy.values()) else []

        if not operations:
            raise ValueError('第 {} 个任务未添加操作'.format(index))

        action_tasks = []
        for op_index, operation in enumerate(operations, 1):
            label = '第 {} 个任务的第 {} 个操作'.format(index, op_index)
            if not isinstance(operation, dict):
                raise ValueError('{}格式错误'.format(label))

            name = to_text(operation.get('name', '')).strip()
            if not name:
                raise ValueError('{}缺少操作名称'.format(label))

            module = to_text(operation.get('module', '')).strip()
            if not module:
                raise ValueError('{}未选择模块'.format(label))
            if module in DISABLED_MODULES:
                raise ValueError('模块 {} 已禁用：{}'.format(module, DISABLED_REASONS[module]))
            if module not in valid_modules:
                raise ValueError('未知模块：{}'.format(module))

            config_text = to_text(operation.get('config_text', ''))
            if config_text.strip():
                try:
                    params = yaml.safe_load(config_text)
                except yaml.YAMLError as exc:
                    raise ValueError('{}的模块配置 YAML 错误：{}'.format(label, exc))
                if params is None:
                    params = {}
            else:
                params = {}
            if not isinstance(params, dict):
                raise ValueError('{}的模块配置必须是 YAML 映射'.format(label))

            action_tasks.append({'name': name, module: params})

        actions.append({
            'hosts': action_hosts,
            'tasks': action_tasks,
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


def write_temp_action(action_doc, job_id):
    path = os.path.join(LOG_DIR, 'task_run_action_' + job_id + '.yaml')
    dump_action_yaml(action_doc, path)
    return path
