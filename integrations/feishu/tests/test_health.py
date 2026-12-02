import json,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from bridge.health import write_health,connection_state
class Health(unittest.TestCase):
 def test_atomic_private_content_free_heartbeat(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'health.json';write_health(p,'connected');value=json.loads(p.read_text());self.assertEqual(value['pid'],os.getpid());self.assertEqual(value['state'],'connected');self.assertEqual(p.stat().st_mode&0o777,0o600)
 def test_sdk_connection_is_required(self):
  self.assertEqual(connection_state(SimpleNamespace(_conn=None)),'connecting');self.assertEqual(connection_state(SimpleNamespace(_conn=SimpleNamespace(open=True))),'connected');self.assertEqual(connection_state(SimpleNamespace(_conn=SimpleNamespace(open=False))),'disconnected');self.assertEqual(connection_state(SimpleNamespace(_conn=object())),'unknown')

 def test_current_websockets_state(self):
  from websockets.protocol import State
  for state,expected in ((State.OPEN,"connected"),(State.CLOSED,"disconnected"),(State.CONNECTING,"connecting")):
   self.assertEqual(connection_state(SimpleNamespace(_conn=SimpleNamespace(state=state))),expected)
