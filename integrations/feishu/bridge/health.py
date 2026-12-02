"""Private, content-free heartbeat for the local suite health check."""
import json,os,time,tempfile
from pathlib import Path

def write_health(path,state):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.health-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as stream:
            os.chmod(name,0o600);json.dump({'pid':os.getpid(),'state':state,'heartbeat_at':int(time.time()*1000)},stream)
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)

def connection_state(client):
    conn=getattr(client,'_conn',None)
    if conn is None:return 'connecting'
    opened=getattr(conn,'open',None)
    if isinstance(opened,bool):return 'connected' if opened else 'disconnected'
    closed=getattr(conn,'closed',None)
    if isinstance(closed,bool):return 'disconnected' if closed else 'connected'
    state=getattr(getattr(conn,'state',None),'name',None)
    if state=='OPEN':return 'connected'
    if state in ('CLOSING','CLOSED'):return 'disconnected'
    if state=='CONNECTING':return 'connecting'
    return 'unknown'
