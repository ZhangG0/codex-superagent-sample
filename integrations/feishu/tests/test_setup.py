import json,unittest
from types import SimpleNamespace
from bridge.setup import bot_identity
class Setup(unittest.TestCase):
 def test_identity_uses_standard_sdk_request(self):
  class Client:
   def request(self,req):
    assert req.uri=='/open-apis/bot/v3/info'
    return SimpleNamespace(success=lambda:True,raw=SimpleNamespace(content=json.dumps({'bot':{'open_id':'ou_example','app_name':'bot'}}).encode()))
  self.assertEqual(bot_identity(Client()),{'open_id':'ou_example','name':'bot'})
