"""原 app.py 的业务逻辑：参数校验、目录树、文件预览。"""
import os

from lib.constants import DEFAULT_ACTION_FILE, DEFAULT_GROUPS_FILE, DEFAULT_HOSTS_FILE


def args_check(action_file, hosts_config_file, groups_config_file, workers, run_step_by_step=False):
    error_messages = {
        'action_file': '',
        'hosts_config_file': '',
        'groups_config_file': '',
        'workers': ''
    }
    if not os.path.exists(action_file):
        error_messages['action_file'] = 'action file {} not exist'.format(action_file)
    if not os.path.exists(hosts_config_file):
        error_messages['hosts_config_file'] = 'hosts file {} not exist'.format(hosts_config_file)
    if groups_config_file != DEFAULT_GROUPS_FILE and not os.path.exists(groups_config_file):
        error_messages['groups_config_file'] = 'groups file {} not exist'.format(groups_config_file)
    if run_step_by_step and workers > 1:
        error_messages['workers'] = '-s option only can be used in single thread mode'
    return error_messages


def get_directory_tree(path):
    tree = []
    for item in os.listdir(path):
        item_path = os.path.join(path, item)
        if os.path.isdir(item_path):
            tree.append({
                'name': item,
                'type': 'directory',
                'children': get_directory_tree(item_path),
            })
        else:
            tree.append({'name': item, 'type': 'file'})
    return tree


def get_file_content(file_path):
    if not file_path:
        raise ValueError('path parameter is required')
    if '..' in file_path:
        raise PermissionError('Invalid file path: path traversal detected')
    allowed_extensions = ['.yaml', '.yml', '.json', '.txt', '.md', '.ini', '.conf']
    if not any(file_path.lower().endswith(ext) for ext in allowed_extensions):
        raise PermissionError('File type not allowed')
    if not os.path.exists(file_path):
        raise FileNotFoundError('File not found')
    if os.path.isdir(file_path):
        raise ValueError('Path is a directory')
    with open(file_path, 'r', encoding='utf-8') as f:
        return f.read()
