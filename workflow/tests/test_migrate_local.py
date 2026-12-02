import errno,fcntl,json,sqlite3,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import suite
from migrate_local import migrate,require_stopped

class Migration(unittest.TestCase):
 def test_state_preserved_without_replaying_or_touching_old_data(self):
  with tempfile.TemporaryDirectory() as d:
   base=Path(d).resolve();old=base/'old workflow';old_bridge=base/'old bridge';new=base/'new/workflow';bridge=base/'new/integrations/feishu'
   old.mkdir();(old_bridge/'var').mkdir(parents=True);new.mkdir(parents=True);(bridge/'.venv/bin').mkdir(parents=True);(bridge/'.venv/bin/python').touch()
   c={'port':4317,'command':[str(old_bridge/'.venv/bin/python'),str(old/'codex_adapter.py')],'bridge':{'enabled':True},'database':'.local/workflow.sqlite3','tokenFile':'.local/workflow.token'}
   (old/'.local').mkdir();(old/'.local/workflow.token').write_text('private-test-fixture')
   for path,table in ((old/'.local/workflow.sqlite3','requirements'),(old_bridge/'var/bridge.sqlite3','jobs')):
    with sqlite3.connect(path) as db:
     db.execute('PRAGMA journal_mode=WAL');db.execute('CREATE TABLE '+table+' (id TEXT,state TEXT)');db.execute('INSERT INTO '+table+' VALUES(?,?)',('original','queued'))
   (old/'config.local.json').write_text(json.dumps(c));(old_bridge/'config.json').write_text(json.dumps({'database':'var/bridge.sqlite3','workflow':{'enabled':True,'spool_directory':'var/workflow-ingress'}}));(old_bridge/'var/workflow-ingress').mkdir();(old_bridge/'var/workflow-ingress/pending.json').write_text('{"id":"original"}');(old_bridge/'var/runtime-health.json').write_text('{}');(old_bridge/'var/credentials.json').write_text('{"local":"test-fixture"}')
   with patch('migrate_local.require_stopped'),patch.object(suite,'ROOT',new),patch.object(suite,'BRIDGE',bridge):
    migrate(old,old_bridge,new,bridge)
    with self.assertRaises(RuntimeError):migrate(old,old_bridge,new,bridge)
   result=json.loads((new/'config.local.json').read_text());self.assertIn(str(bridge),result['command'][0]);self.assertEqual(result['database'],str(new/'.local/workflow.sqlite3'))
   for path,table in ((new/'.local/workflow.sqlite3','requirements'),(bridge/'var/bridge.sqlite3','jobs')):
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
     self.assertEqual(db.execute('SELECT * FROM '+table).fetchall(),[('original','queued')]);self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0],'delete')
   self.assertTrue((bridge/'var/workflow-ingress/pending.json').exists());self.assertFalse((bridge/'var/runtime-health.json').exists());self.assertTrue((old/'config.local.json').exists());self.assertEqual((new/'config.local.json').stat().st_mode&0o777,0o600)
 def test_active_bridge_refuses_migration(self):
  with tempfile.TemporaryDirectory() as d:
   bridge=Path(d);(bridge/'var').mkdir()
   with (bridge/'var/bridge.lock').open('a') as lock,patch('migrate_local.socket.socket') as sock:
    sock.return_value.__enter__.return_value.connect_ex.return_value=errno.ECONNREFUSED
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with self.assertRaisesRegex(RuntimeError,'仍在运行'):require_stopped({'port':4317},bridge)
