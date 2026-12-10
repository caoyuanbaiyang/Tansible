"""模块发现与配置模板加载。"""
import os
import sys

from .core import MODEL_DIR, MODULE_TEMPLATES_DIR, to_text, rel_path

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
