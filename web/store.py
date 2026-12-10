"""SQLite 存储与 hosts/groups 加载、搜索。"""
import json
import os
import sqlite3
from datetime import datetime

import yaml

import lib.constants as C
from lib.hosts import hosts as HostsResolver

from .core import (
    DB_PATH, DEFAULT_GROUPS_FILE, DEFAULT_HOSTS_FILE, LOG_DIR, to_text,
    rel_path, resolve_config_path,
)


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


def clear_meta(keys):
    conn = db_conn()
    for key in keys:
        conn.execute("DELETE FROM meta WHERE key=?", (key,))
    conn.commit()
    conn.close()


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
                (to_text(name), json.dumps(members, ensure_ascii=False), source, loaded_at),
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
