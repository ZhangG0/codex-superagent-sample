"""Move a stopped two-repository installation without replaying its messages."""
import errno
from contextlib import closing
import fcntl
import json
import os
import shutil
import socket
import sqlite3
from pathlib import Path


def require_stopped(config, bridge, database=None):
    with socket.socket() as connection:
        connection.settimeout(2)
        result = connection.connect_ex(('127.0.0.1', config.get('port', 4317)))
        if result == 0:
            raise RuntimeError('请先停止旧服务，再迁移；不会中断正在执行的任务。')
        if result != errno.ECONNREFUSED:
            raise RuntimeError('无法确认旧服务已停止，未迁移。')
    lock = (database.parent if database else bridge / 'var') / 'bridge.lock'
    if lock.exists():
        with lock.open('a') as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError('旧飞书入口仍在运行，请先整套停止。') from None


def copy_database(source, destination):
    if not source.exists():
        raise RuntimeError('原数据库不存在，未创建空数据库：' + str(source))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as old:
        with closing(sqlite3.connect(destination)) as new:
            old.backup(new)
            # A cold snapshot must be readable without pre-existing WAL/SHM files.
            # Store enables WAL again when the new service opens this database.
            new.execute("PRAGMA journal_mode=DELETE")
            if new.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise RuntimeError('数据库迁移校验未通过。')
    os.chmod(destination, 0o600)


def migrate(old_workflow, old_bridge, workflow, bridge):
    aliases = ((old_workflow.expanduser().absolute(), workflow.expanduser().resolve()), (old_bridge.expanduser().absolute(), bridge.expanduser().resolve()))
    old_workflow, old_bridge, workflow, bridge = [p.expanduser().resolve() for p in (old_workflow, old_bridge, workflow, bridge)]
    if workflow == old_workflow or bridge == old_bridge:
        raise RuntimeError('新旧目录必须分开。')
    if (workflow / 'config.local.json').exists() or (bridge / 'config.json').exists() or (bridge / 'var').exists():
        raise RuntimeError('新安装已有配置或数据，未覆盖。请核对后使用空白安装目录。')
    c = json.loads((old_workflow / 'config.local.json').read_text())
    b = json.loads((old_bridge / 'config.json').read_text())
    require_stopped(c, old_bridge, (old_bridge / b.get('database', 'var/bridge.sqlite3')).resolve())

    def rewrite(value):
        if isinstance(value, dict):
            return {key: rewrite(item) for key, item in value.items()}
        if isinstance(value, list):
            return [rewrite(item) for item in value]
        if isinstance(value, str):
            for before, after in ((old_workflow, workflow), (old_bridge, bridge), *aliases):
                if value == str(before) or value.startswith(str(before) + os.sep):
                    return str(after) + value[len(str(before)):]
        return value

    original_c, original_b = c, b
    c, b = rewrite(c), rewrite(b)
    var = bridge / 'var'
    source_database = (old_bridge / original_b.get('database', 'var/bridge.sqlite3')).resolve()
    # The SQLite backup API includes committed WAL data; never copy a live DB file.
    if (old_bridge / 'var').exists():
        def ignored(directory, names):
            return [name for name in names if name in ('runtime-health.json', 'bridge.lock') or (Path(directory) / name).resolve() in (source_database, Path(str(source_database) + '-wal'), Path(str(source_database) + '-shm'))]
        shutil.copytree(old_bridge / 'var', var, ignore=ignored)
    else:
        var.mkdir(parents=True)
    os.chmod(var, 0o700)
    for item in var.rglob("*"):
        os.chmod(item, 0o700 if item.is_dir() else 0o600)
    copy_database(source_database, var / 'bridge.sqlite3')
    b['database'] = 'var/bridge.sqlite3'

    # External application data keeps its location. Explicit data inside the old
    # checkout moves with the new checkout using SQLite backup/private file copy.
    for key, is_database in (('database', True), ('tokenFile', False)):
        if key not in original_c:
            continue
        source = (old_workflow / original_c[key]).resolve()
        if source.is_relative_to(old_workflow):
            destination = workflow / source.relative_to(old_workflow)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if is_database:
                copy_database(source, destination)
            elif source.exists():
                shutil.copy2(source, destination)
                os.chmod(destination, 0o600)
            c[key] = str(destination)

    for name in ('returns',):
        source = old_workflow / '.local' / name
        if source.exists():
            shutil.copytree(source, workflow / '.local' / name)
    queue = old_workflow / '.local/queue-command.json'
    if queue.exists():
        target = workflow / '.local/queue-command.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(rewrite(json.loads(queue.read_text())), ensure_ascii=False))
        os.chmod(target, 0o600)

    # Import only after copying state so the existing install is never touched.
    import suite
    suite.write_json(bridge / 'config.json', b)
    suite.write_json(workflow / 'config.local.json', c)
    suite.prepare()
    print('本机配置、飞书队列与待发送记录已迁移；原目录保留，尚未启动新服务。')
