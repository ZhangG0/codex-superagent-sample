import sys
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

from bridge.codex import Codex, DesktopQueue, RpcError, source_message_id


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.codex = Codex([sys.executable, str(Path(__file__).with_name('fake_rpc.py'))])

    def tearDown(self):
        self.codex.close()

    def test_completion_before_start_response_is_retained(self):
        turns = []
        text = self.codex.run({'thread_id': 'thread_a', 'sender_id': 'user',
                               'message_id': 'msg', 'prompt': '测试'}, turns.append, threading.Event())
        self.assertEqual(text, '协议测试回答')
        self.assertEqual(turns, ['turn_a'])

    def test_rpc_error_is_not_success(self):
        with self.assertRaises(RpcError):
            self.codex.call('unknown', {})

    def test_remote_approval_is_not_automatically_granted(self):
        self.codex.call('test/approval', {})
        self.assertEqual(self.codex.events.get(timeout=2)['method'], 'bridge/approvalRequired')


class DesktopQueueTests(unittest.TestCase):
    def test_queue_correlates_reply_without_resuming_desktop_writer(self):
        adapter = DesktopQueue.__new__(DesktopQueue)
        adapter.queue_command = ['codex', 'queue']
        completed = {'id': 'new_turn', 'status': 'completed', 'items': [
            {'type': 'userMessage', 'content': [{'type': 'text', 'text': '[FEISHU_BRIDGE_MESSAGE_ID:om_1]\n测试'}]},
            {'type': 'agentMessage', 'phase': 'final_answer', 'text': 'OK'}]}
        pages = iter([{'data': [{'id': 'old_turn'}]}, {'data': [completed]}])
        adapter.turns = lambda tid, cursor=None: next(pages)
        attached = []
        with patch('bridge.codex.subprocess.run', return_value=SimpleNamespace(returncode=0)) as submit:
            text = adapter.run({'thread_id': 'tid', 'message_id': 'om_1', 'sender_id': 'any', 'prompt': '测试'},
                               attached.append, threading.Event())
        self.assertEqual(text, 'OK')
        self.assertEqual(attached, ['new_turn'])
        args = submit.call_args.args[0]
        self.assertEqual(args[:4], ['codex', 'queue', '--thread', 'tid'])
        self.assertIn('[FEISHU_BRIDGE_MESSAGE_ID:om_1]', args[-1])

    def test_submission_error_does_not_wait_or_claim_success(self):
        adapter = DesktopQueue.__new__(DesktopQueue)
        adapter.queue_command = ['codex', 'queue']
        adapter.turns = lambda tid: {'data': []}
        with patch('bridge.codex.subprocess.run', return_value=SimpleNamespace(returncode=1)):
            with self.assertRaises(RpcError):
                adapter.run({'thread_id': 'tid', 'message_id': 'om_1', 'sender_id': 'any', 'prompt': '测试'},
                            lambda t: None, threading.Event())

    def test_resume_warning_is_uncertain_even_when_queue_command_succeeds(self):
        adapter = DesktopQueue.__new__(DesktopQueue)
        adapter.queue_command = ['codex', 'queue', '--resume']
        adapter.turns = lambda tid: {'data': []}
        with patch('bridge.codex.subprocess.run', return_value=SimpleNamespace(returncode=0, stderr='warning: failed to resume session')):
            with self.assertRaisesRegex(RpcError, 'inspect original queue'):
                adapter.run({'thread_id': 'tid', 'message_id': 'om_1', 'prompt': 'test'}, lambda _: None, threading.Event())

    def test_marker_only_matches_user_items(self):
        self.assertIsNone(source_message_id({'items': [{'type': 'agentMessage', 'text': '[FEISHU_BRIDGE_MESSAGE_ID:fake]'}]}))

    def test_unfinished_interrupted_snapshot_waits_for_completion(self):
        adapter = DesktopQueue.__new__(DesktopQueue)
        adapter.queue_command = ['codex', 'queue']
        items = [{'type': 'userMessage', 'content': [{'type': 'text', 'text': '[FEISHU_BRIDGE_MESSAGE_ID:om_1]'}]}]
        pages = iter([{'data': []},
                      {'data': [{'id': 't', 'status': 'interrupted', 'completedAt': None, 'items': items}]},
                      {'data': [{'id': 't', 'status': 'completed', 'items': items + [
                          {'type': 'agentMessage', 'phase': 'final_answer', 'text': '完成'}]}]}])
        adapter.turns = lambda tid, cursor=None: next(pages)
        stop = SimpleNamespace(is_set=lambda: False, wait=lambda delay: None)
        with patch('bridge.codex.subprocess.run', return_value=SimpleNamespace(returncode=0)):
            self.assertEqual(adapter.run({'thread_id': 'tid', 'message_id': 'om_1', 'sender_id': 'any', 'prompt': '测试'},
                                         lambda t: None, stop), '完成')


if __name__ == '__main__':
    unittest.main()

class StartupDeadlineTests(unittest.TestCase):
    def test_no_turn_is_a_startup_failure_not_a_resubmission(self):
        adapter = DesktopQueue.__new__(DesktopQueue)
        adapter.queue_command = ['codex', 'queue', '--resume']
        adapter.turns = lambda tid, cursor=None: {'data': []}
        with patch('bridge.codex.subprocess.run', return_value=SimpleNamespace(returncode=0, stderr='')) as submit, patch('bridge.codex.time.monotonic', side_effect=[0,0,0,121]):
            with self.assertRaisesRegex(RpcError, 'startup was not confirmed'):
                adapter.run({'thread_id':'tid','message_id':'om_1','prompt':'test','startup_timeout':120},lambda _: None,threading.Event())
            self.assertEqual(submit.call_count,1)

class ObserveOnlyTests(unittest.TestCase):
    def test_reattaches_original_marker_without_submitting_again(self):
        adapter = DesktopQueue.__new__(DesktopQueue)
        adapter.queue_command = ['codex', 'queue', '--resume']
        turn = {'id':'original-turn','status':'completed','items':[
            {'type':'userMessage','content':[{'type':'text','text':'[FEISHU_BRIDGE_MESSAGE_ID:X-original]'}]},
            {'type':'agentMessage','phase':'final_answer','text':'原任务完成'}]}
        adapter.turns = lambda tid, cursor=None: {'data':[turn]}
        attached = []
        with patch('bridge.codex.subprocess.run') as submit:
            result=adapter.run({'thread_id':'tid','message_id':'X-original','prompt':'unused','observe_only':True},attached.append,threading.Event())
        self.assertEqual(result,'原任务完成');self.assertEqual(attached,['original-turn']);submit.assert_not_called()

class AutomaticStartupTests(unittest.TestCase):
    def run_case(self, pages, warning='', fail_open=False):
        adapter = DesktopQueue.__new__(DesktopQueue)
        adapter.queue_command = ['codex','queue','--resume']
        sequence=iter(pages)
        adapter.turns=lambda tid,cursor=None:next(sequence)
        ticks=iter(range(0,1800,5))
        wake=SimpleNamespace(calls=0)
        def open_original():
            wake.calls+=1
            if fail_open: raise OSError('desktop unavailable')
        stop=SimpleNamespace(is_set=lambda:False,wait=lambda _:None)
        attached=[]
        with patch('bridge.codex.time.monotonic',side_effect=lambda:next(ticks)), patch('bridge.codex.subprocess.run',return_value=SimpleNamespace(returncode=0,stderr=warning)) as submit:
            try:
                result=adapter.run({'thread_id':'tid','message_id':'X-original','prompt':'original','startup_timeout':120,'startup_wake_after':10,'on_startup_pending':open_original},attached.append,stop)
                return result,wake.calls,submit.call_count,attached
            except RpcError:
                self.assertEqual(submit.call_count,1)
                self.assertEqual(wake.calls,1)
                raise
    def completed(self):
        return {'data':[{'id':'original-turn','status':'completed','items':[
            {'type':'userMessage','content':[{'type':'text','text':'[FEISHU_BRIDGE_MESSAGE_ID:X-original]'}]},
            {'type':'agentMessage','phase':'final_answer','text':'original result'}]}]}
    def test_cold_window_auto_opens_once_and_correlates_original(self):
        result,wakes,submits,attached=self.run_case([{'data':[]},{'data':[]},{'data':[]},self.completed()])
        self.assertEqual((result,wakes,submits,attached),('original result',1,1,['original-turn']))
    def test_resume_warning_uses_desktop_fallback_without_resubmit(self):
        result,wakes,submits,_=self.run_case([{'data':[]},{'data':[]},self.completed()],warning='warning: failed to resume')
        self.assertEqual((result,wakes,submits),('original result',1,1))
    def test_already_started_window_never_opens_again(self):
        _,wakes,submits,_=self.run_case([{'data':[]},self.completed()])
        self.assertEqual((wakes,submits),(0,1))
    def test_failed_open_preserves_queued_identity(self):
        with self.assertRaisesRegex(RpcError,'Original chat startup failed'):
            self.run_case([{'data':[]},{'data':[]}],fail_open=True)
