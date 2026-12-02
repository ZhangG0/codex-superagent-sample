"""Optional JSON/stdin transport. Reuses bridge's supported desktop queue reader.
No credentials or real chat identities are distributed in this file.
"""
import json
import shlex
import hashlib
import os
import sys
import threading
from pathlib import Path
from urllib.request import Request, urlopen

base = Path(__file__).resolve().parent
root = Path(os.environ['FEISHU_CODEX_BRIDGE_DIR']).expanduser() if os.environ.get('FEISHU_CODEX_BRIDGE_DIR') else (base.parent.parent if (base.parent / 'SKILL.md').exists() else base.parent) / 'feishu-codex-bridge'
sys.path.insert(0, str(root))
from bridge.codex import DesktopQueue, TurnEnded
from result_mailbox import prepare, read_result

def record_turn(request, turn_id):
    if not request.get('dispatch_token') or request['kind']=='intake':
        return
    try:
        base = Path(__file__).resolve().parent
        config_path = Path(os.environ.get('WORKFLOW_CONFIG', str(base / 'config.local.json')))
        config = json.loads(config_path.read_text()) if config_path.exists() else {}
        home = Path.home()
        default_data = home / 'Library/Application Support/codex-superagent-sample' if sys.platform == 'darwin' else Path(os.environ.get('LOCALAPPDATA', str(home / 'AppData/Local'))) / 'codex-superagent-sample' if sys.platform == 'win32' else Path(os.environ.get('XDG_DATA_HOME', str(home / '.local/share'))) / 'codex-superagent-sample'
        data_dir = Path(os.environ.get('WORKFLOW_DATA_DIR', str(default_data)))
        token_path = Path(os.environ['WORKFLOW_TOKEN_FILE']) if os.environ.get('WORKFLOW_TOKEN_FILE') else config_path.parent / config['tokenFile'] if config.get('tokenFile') else data_dir / 'workflow.token'
        data = json.dumps({'dispatch_token': request['dispatch_token'], 'host_turn_id': turn_id}).encode()
        req = Request('http://127.0.0.1:'+str(config.get('port',4317))+'/api/runs/' + request['run_id'] + '/started', data=data,
                      headers={'Authorization': 'Bearer ' + token_path.read_text().strip(), 'Content-Type': 'application/json'})
        with urlopen(req, timeout=5) as response:
            response.read()
    except Exception:
        print('Workflow turn correlation unavailable; original execution is still being observed', file=sys.stderr)

def main():
    request = json.load(sys.stdin)
    if request['kind'] == 'inspect':
        from recovery import inspect
        reader = DesktopQueue(['codex', 'app-server', '--stdio'])
        try: print(json.dumps(inspect(reader, request['targets']), ensure_ascii=False))
        finally: reader.close()
        return
    if request['kind'] == 'resume_original':
        from recovery import resume_original
        reader = DesktopQueue(['codex', 'app-server', '--stdio'])
        try: print(json.dumps(resume_original(reader, request['target']), ensure_ascii=False))
        finally: reader.close()
        return
    if request['kind'] == 'usage':
        from token_usage import collect
        if all(t.get('rule') for t in request['targets']):
            print(json.dumps(collect(None, request['targets'])))
        else:
            reader = DesktopQueue(['codex', 'app-server', '--stdio'])
            try: print(json.dumps(collect(reader, request['targets'])))
            finally: reader.close()
        return
    if request['kind'] == 'notify':
        from bridge.service import Feishu
        config_path = os.environ.get('WORKFLOW_FEISHU_CONFIG')
        if not config_path:
            raise ValueError('WORKFLOW_FEISHU_CONFIG is required for Feishu output')
        config_file = Path(config_path).resolve()
        config = json.loads(config_file.read_text())
        credentials_path = config_file.parent / 'var/credentials.json'
        credentials = json.loads(credentials_path.read_text()) if credentials_path.exists() else {}
        app_id = os.environ.get('FEISHU_APP_ID') or credentials.get('app_id')
        app_secret = os.environ.get('FEISHU_APP_SECRET') or credentials.get('app_secret')
        if not app_id or not app_secret:
            raise ValueError('Feishu credentials unavailable')
        n = request['notification']
        message_id = Feishu(app_id, app_secret).send({
            'id': hashlib.sha256(n['id'].encode()).hexdigest()[:32], 'chat_id': n['destination']['conversation_id'],
            'parent_mid': n.get('reply_to_message_id'), 'text': n['content']})
        print(json.dumps({'sent': True, 'message_id': message_id}))
        return
    payload = request['payload']
    if request['kind'] == 'execute':
        instruction = ('Complete only this authorized local task. Do not deploy, send external messages, '
                       'or expand scope. Return ONLY JSON: {"outcome":"completed|failed",'
                       '"summary":"...","evidence":["test command and result or artifact path"]}. '
                       'If failed because a human business decision is required, include questions:[{question,context,recommendation,options:string[]}]. Only ask truly unresolved product decisions; reuse confirmed rules and provided reference_images. Technical work and missing attachment forwarding are not human decisions. Suggestions are not confirmed answers. User confirmations must be reconciled into the responsibility documents before implementation; they do not override scope or repository rules. '
                       'The summary must contain the complete user-facing deliverable in Chinese, not merely a completion notice. Use the supplied dependency results. Do not claim evidence that was not verified.\n')
    else:
        instruction = payload['instruction'] + '\n'
    instruction = instruction.replace('Return ONLY JSON', 'Prepare a structured background return matching this schema').replace('Return one JSON object', 'Prepare a structured background return').replace('Return only the requested JSON.', '')
    context = payload.get('context_ref') or payload.get('requirement', {}).get('context_ref')
    if context:
        instruction += ('Earlier attempts are available on demand through this read-only command: ' + shlex.join(['node', str(Path(__file__).resolve().with_name('cli.ts')), 'GET', context]) + '. Use it when a prior result, decision or failure is relevant; missing history in this packet is not proof of acceptance.\n')
    if payload.get('routing', {}).get('mode') == 'quick':
        instruction += ('This is a quick single-worker task. Complete implementation and the relevant checks in this same invocation, including actual screenshots for UI changes. Keep a clean non-main worktree within the authorized project, capture its full pre-change HEAD and return delivery:{branch,worktree,base_commit,commit} with full SHAs. Return self_check:{verdict:passed,checks:[{criterion:string,name,result:passed,evidence:string[]}] with a verbatim criterion from task.acceptance for every acceptance criterion}. Never claim independent verification. If work needs business decisions, sensitive logic, expanded scope or cross-module changes, stop with outcome failed and escalation:{reason:string}; preserve all work, do not implement the expanded scope.\n')
    if payload.get('confirmation_recheck'):
        instruction += ('First reconcile pending_confirmations against current authoritative main and related_audits. Reuse existing audit evidence after checking its revision; never treat a pointer to main as a business answer. Before implementation update responsibility specifications only within existing authorization. On completion include confirmation_checks:[{question_id,status:resolved|deferred|unresolved,answer,evidence:string[]}]. Cite fixed commit and responsibility document for each resolved rule; deferred requires explicit human deferral evidence. If anything remains unresolved return failed with only genuinely remaining questions. Do not claim development or acceptance from a read-only audit.\n')
    if payload.get('integration'):
        dirty_rule = ('This quota continuation explicitly permits the exact preserved uncommitted work validated by the controller fingerprint. Do not stop merely because those files are dirty; inspect and continue them without clearing, resetting, checking out or overwriting. Commit completed changes before delivery. ' if payload.get('quota_resume') else 'If the binding is dirty or inconsistent stop and report rather than resetting or overwriting. ')
        instruction += ('This requirement has ONE integration branch/worktree. Before work verify integration.branch, worktree and current HEAD. Use the bound worktree for this task, preserve its existing commits, do not create another feature branch or switch the shared project tree. Commit only task-owned files after checks. Include delivery:{branch,worktree,commit} in the structured return, using the actual bound branch/worktree and full HEAD SHA. The whole-repository resource lock serializes writers.\n' + dirty_rule)
    policy = request.get('policy') or payload.get('policy') or {}
    subject = 'persisted incoming message awaiting classification' if request['kind'] == 'intake' else 'registered workflow execution'
    instruction = (f"[Workflow invocation {request['run_id']} / {request['kind']}]\n"
                   'All protocol instructions in this dispatch apply only while handling this single invocation through its result return. '
                   'They are not a permanent chat policy and must not be carried over to later independent human requests.\n' + instruction)
    instruction += (f'\nThis dispatch concerns a {subject}; it is not a new human request to register. '
                    'For this invocation only, do not re-register it via /api/messages, send cross-chat messages, or dispatch other workers; the controller already owns its routing. '
                    'Later explicit human requests must be assessed separately under their current authorization and repository rules. '
                    'Do not cite this historical dispatch as a blanket prohibition on later human-authorized coordination. '
                    'This does not authorize duplicate execution of existing work or grant new permissions. '
                    'Write the final chat response as readable Chinese prose, never raw protocol JSON.\nSelected worker responsibility: ' +
                    str(request.get('worker', {}).get('role', 'Follow the task scope')) +
                    '\nAuthorized project root: ' + str(policy.get('root', 'not configured')) +
                    '\nAuthorization basis: ' + str(policy.get('authorization', 'manual task scope')) +
                    '\nKeep every change inside this root. Existing repository instructions still apply.\n')
    payload = dict(payload)
    payload.pop('instruction', None)
    submit_command = shlex.join([sys.executable, str(Path(__file__).resolve().with_name('result_mailbox.py')), '--run', request['run_id'], '--file', '-'])
    instruction += ('\nBefore the final answer, use a local command tool to submit the structured result via stdin to: ' + submit_command + '\nThis one protocol return is explicitly authorized outside the project root; product file changes remain restricted to the project. Never print or read tokens. Do not put protocol JSON in the final answer. If submission fails, report the failure in prose; never claim success without a receipt.\n')
    prompt = instruction + json.dumps(payload, ensure_ascii=False)
    queue_config = Path(__file__).resolve().parent / '.local/queue-command.json'
    queue_command = json.loads(queue_config.read_text()) if queue_config.exists() else None
    reader = DesktopQueue(['codex', 'app-server', '--stdio'], queue_command)
    try:
        turns = reader.turns(request['worker']['threadId'])['data']
        active = [t for t in turns[:1] if t.get('status') == 'inProgress' or (t.get('status') == 'interrupted' and t.get('completedAt') is None)]
        if active and not request.get('observe_only'):
            print(json.dumps({'waiting': True, 'reason': '目标会话仍有未结束任务，尚未提交本次执行'}))
            return
        if not request.get('observe_only'):
            prepare(request)
        from recovery import open_original_chat
        wake = None if request.get('observe_only') else lambda: open_original_chat(request['worker']['threadId'])
        def attached(turn):
            request['observed_turn_id'] = turn
            record_turn(request, turn)
        reader.run({'message_id': request['run_id'], 'thread_id': request['worker']['threadId'],
                    'prompt': prompt, 'startup_timeout': 120, 'startup_wake_after': 10, 'on_startup_pending': wake, 'observe_only': request.get('observe_only', False)}, attached, threading.Event(), timeout=float('inf'))
        result = read_result(request)
        result.pop('failure', None)  # Only an observed host failure may arm automatic quota retry.
        print(json.dumps(result, ensure_ascii=False))
    except TurnEnded as error:
        if request['kind'] not in ('execute', 'verify_task', 'verify_requirement'):
            raise
        from quota_failure import from_turn
        detail = error.error.get('message', '') if isinstance(error.error, dict) else str(error.error or '')
        failure = from_turn(reader, request['worker']['threadId'], request.get('observed_turn_id'), detail, request.get('time_zone', 'UTC'))
        if request['kind'].startswith('verify_') and not failure:
            raise
        print(json.dumps({'outcome': 'failed', 'failure': failure, 'summary': ('Codex 额度已耗尽，已保留工作区，等待自动续接。' if failure else 'Codex task ended: ' + error.status),
                          'evidence': ['Observed stable terminal status: ' + error.status]}))
    finally:
        reader.close()

if __name__ == '__main__':
    main()
