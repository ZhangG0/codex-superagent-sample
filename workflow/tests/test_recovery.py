import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'integrations'/'feishu'))
from recovery import inspect
class Reader:
 def __init__(self,path,turns):self.path=path;self.page=turns
 def call(self,method,args):
  if method!='thread/read':raise AssertionError('Mutation attempted')
  return {'thread':{'path':str(self.path)}}
 def turns(self,*args):return {'data':self.page}
class Recovery(unittest.TestCase):
 def test_requires_original_terminal_evidence(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'log';p.write_text('')
   target={'id':'X-task','thread_id':'thread','host_turn_id':'turn'}
   r=inspect(Reader(p,[]),[target])['records'][0];self.assertEqual(r['status'],'unknown')
   r=inspect(Reader(p,[{'id':'turn','status':'interrupted','completedAt':None}]),[target])['records'][0];self.assertEqual(r['status'],'running')
   r=inspect(Reader(p,[{'id':'turn','status':'completed','completedAt':123}]),[target])['records'][0];self.assertEqual(r['status'],'ended')
   p.write_text(json.dumps({'type':'event_msg','payload':{'type':'task_complete','turn_id':'other','completed_at':123}}));self.assertEqual(inspect(Reader(p,[]),[target])['records'][0]['status'],'unknown')
   p.write_text(json.dumps({'type':'event_msg','payload':{'type':'task_complete','turn_id':'turn','completed_at':123}}));self.assertEqual(inspect(Reader(p,[]),[target])['records'][0]['status'],'ended')
 def test_missing_local_log_still_uses_native_terminal_evidence(self):
  reader=Reader('/nonexistent/workflow-test-log',[{'id':'turn','status':'completed','completedAt':123}])
  self.assertEqual(inspect(reader,[{'id':'X-test','thread_id':'thread','host_turn_id':'turn'}])['records'][0]['status'],'ended')
if __name__=='__main__':unittest.main()

class ResumeOriginal(unittest.TestCase):
 def test_opens_original_deep_link_and_only_accepts_correlated_turn(self):
  from recovery import resume_original
  from unittest.mock import patch
  target={'id':'X-original','thread_id':'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee','kind':'execute'}
  opened=[]
  with patch('recovery.inspect',side_effect=[{'records':[{'status':'unknown'}]},{'records':[{'status':'running','turn_id':'original'}]}]):
   result=resume_original(None,target,opener=opened.append,wait=lambda _:None)
  self.assertEqual(opened,['codex://threads/'+target['thread_id']]);self.assertEqual(result['turn_id'],'original')
 def test_unstarted_chat_is_not_reported_as_running(self):
  from recovery import resume_original
  from unittest.mock import patch
  with patch('recovery.inspect',return_value={'records':[{'status':'unknown'}]}):
   r=resume_original(None,{'id':'X-original','thread_id':'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'},opener=lambda _:None,attempts=1,wait=lambda _:None)
  self.assertEqual(r['status'],'unknown')

class VerificationQuotaRecovery(unittest.TestCase):
 def test_only_correlated_failed_host_quota_arms_recovery(self):
  error={'message':'You have hit your usage limit. try again at 4:50 PM.'}
  reader=Reader('/nonexistent/log',[{'id':'turn','status':'failed','completedAt':123,'error':error}])
  target={'id':'X-quota-readonly-test','thread_id':'thread','host_turn_id':'turn','kind':'verify_task','time_zone':'Asia/Shanghai'}
  record=inspect(reader,[target])['records'][0]
  self.assertEqual(record['failure']['kind'],'quota')
  self.assertTrue(record.get('result_missing'))
  record=inspect(reader,[{**target,'host_turn_id':'other'}])['records'][0]
  self.assertNotIn('failure',record)
 def test_terminal_log_without_error_still_checks_original_native_failure(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'log';path.write_text(json.dumps({'type':'event_msg','payload':{'type':'task_complete','turn_id':'turn','completed_at':123}}))
   reader=Reader(path,[{'id':'turn','status':'failed','completedAt':123,'error':{'message':'You have hit your usage limit. try again at 4:50 PM.'}}])
   result=inspect(reader,[{'id':'X-native-quota-test','thread_id':'thread','host_turn_id':'turn','kind':'verify_requirement','time_zone':'Asia/Shanghai'}])['records'][0]
   self.assertEqual(result['failure']['kind'],'quota')
