import io,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import codex_adapter
class PromptDispatch(unittest.TestCase):
 def test_context_prompt_reaches_queue_for_execute_and_verification(self):
  for kind in ('execute','verify_task'):
   jobs=[]
   class Queue:
    def __init__(self,*args):pass
    def turns(self,*args):return {'data':[]}
    def run(self,job,*args,**kwargs):jobs.append(job)
    def close(self):pass
   payload={'context_ref':'/api/requirements/R-example/history'} if kind=='execute' else {'instruction':'Verify current delivery','requirement':{'context_ref':'/api/requirements/R-example/history'}}
   request={'kind':kind,'run_id':'X-test-preflight','worker':{'threadId':'fake-thread'},'payload':payload}
   with patch.object(codex_adapter,'DesktopQueue',Queue),patch.object(codex_adapter,'prepare') as prepare,patch.object(codex_adapter,'read_result',return_value={'outcome':'completed','summary':'test','evidence':['mock']}),patch('sys.stdin',io.StringIO(json.dumps(request))),patch('sys.stdout',new_callable=io.StringIO) as output:
    codex_adapter.main()
    self.assertEqual(len(jobs),1)
    self.assertIn('cli.ts GET /api/requirements/R-example/history',jobs[0]['prompt'])
    self.assertIn('result_mailbox.py',jobs[0]['prompt'])
    prepare.assert_called_once()
    self.assertEqual(json.loads(output.getvalue())['outcome'],'completed')
 def test_verification_host_quota_is_returned_to_controller(self):
  from bridge.codex import TurnEnded
  for kind in ('verify_task','verify_requirement'):
   class Queue:
    def __init__(self,*args):pass
    def turns(self,*args):return {'data':[]}
    def run(self,*args,**kwargs):raise TurnEnded('failed',{'message':'You have hit your usage limit.'})
    def close(self):pass
   request={'kind':kind,'run_id':'X-test-quota','worker':{'threadId':'fake-thread'},'payload':{'instruction':'Read only verification'}}
   with patch.object(codex_adapter,'DesktopQueue',Queue),patch.object(codex_adapter,'prepare'),patch('quota_failure.from_turn',return_value={'kind':'quota','retry_at':123}),patch('sys.stdin',io.StringIO(json.dumps(request))),patch('sys.stdout',new_callable=io.StringIO) as output:
    codex_adapter.main()
    self.assertEqual(json.loads(output.getvalue())['failure']['kind'],'quota')
