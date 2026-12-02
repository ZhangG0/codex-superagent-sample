"""Inspect original executions only. Never submit or resume a Codex turn."""
import json
from pathlib import Path
from token_usage import parse_rollout

def inspect(reader,targets):
    cache={};records=[]
    for t in targets:
        host_error=''
        result={'id':t['id'],'status':'unknown','evidence':'未找到足以确认原执行结束的记录'}
        try:
            tid=t['thread_id']
            if tid not in cache:
                markers={};ends={}
                try:
                    thread=reader.call('thread/read',{'threadId':tid,'includeTurns':False})['thread']
                    lines=Path(thread['path']).read_text().splitlines();_,markers=parse_rollout(lines,tid)
                    for line in lines:
                        try:r=json.loads(line);p=r.get('payload') or {}
                        except ValueError:continue
                        if r.get('type')=='event_msg' and p.get('type')=='task_complete' and p.get('completed_at'):
                            ends[p.get('turn_id')]=p['completed_at']
                except Exception:
                    pass # Native read-only inspection can still work when local logs are unavailable.
                cache[tid]=(markers,ends)
            markers,ends=cache[tid];turn=t.get('host_turn_id') or markers.get(t['id'])
            if t.get('host_turn_id') and markers.get(t['id']) and t['host_turn_id']!=markers[t['id']]:
                records.append({**result,'evidence':'原执行标识不一致，需人工核对'});continue
            if turn and turn in ends:
                result={'id':t['id'],'turn_id':turn,'status':'ended','evidence':f'原始日志 task_complete: turn={turn}, completed_at={ends[turn]}'}
            else:
                page=reader.turns(tid)
                for _ in range(100):
                    from bridge.codex import source_message_id
                    found=next((r for r in page['data'] if r['id']==turn or source_message_id(r)==t['id']),None)
                    if found:
                        host_error=found.get('error') or ''
                        ended=found.get('status') in ('completed','failed','interrupted') and found.get('completedAt') is not None
                        result={'id':t['id'],'turn_id':found['id'],'status':'ended' if ended else 'running','evidence':f"原窗口状态 {found.get('status')}, completedAt={found.get('completedAt')}"};break
                    if not page.get('nextCursor'):break
                    page=reader.turns(tid,page['nextCursor'])
        except Exception:
            result['evidence']='原窗口或日志暂时无法读取，保留占用'
        if result['status']=='ended' and t.get('kind'):
            try:
                from result_mailbox import read_result
                result['result']=read_result({'run_id':t['id'],'kind':t['kind']})
            except Exception:
                result['result_missing']=True
                result['evidence']+='；没有可用的结构化回传，可人工核对后取消，不能冒充成功'
        if result['status']=='ended' and not result.get('result') and t.get('kind') in ('verify_task','verify_requirement'):
            from quota_failure import from_turn
            failure=from_turn(reader,t.get('thread_id'),result.get('turn_id'),host_error.get('message','') if isinstance(host_error,dict) else str(host_error),t.get('time_zone','UTC'))
            if not failure and result.get('turn_id'):
                try:
                    page=reader.turns(t.get('thread_id'))
                    for _ in range(100):
                        found=next((x for x in page['data'] if x['id']==result['turn_id']),None)
                        if found:
                            if found.get('status')=='failed' and found.get('completedAt') is not None:
                                error=found.get('error') or ''
                                failure=from_turn(reader,t.get('thread_id'),result['turn_id'],error.get('message','') if isinstance(error,dict) else str(error),t.get('time_zone','UTC'))
                            break
                        if not page.get('nextCursor'):break
                        page=reader.turns(t.get('thread_id'),page['nextCursor'])
                except Exception:pass
            if failure: result['failure']=failure
        records.append(result)
    return {'records':records}


def open_original_chat(tid, opener=None):
    """Use the desktop's existing chat route; never submit a prompt."""
    import re, sys, subprocess
    if not re.fullmatch(r'[0-9a-fA-F-]{36}', tid):
        raise ValueError('Invalid original desktop chat identity')
    if opener is None:
        if sys.platform != 'darwin':
            raise RuntimeError('当前平台未配置桌面恢复通道；原队列保留。')
        opener = lambda url: subprocess.run(['open', url], check=True, capture_output=True, timeout=10)
    opener('codex://threads/' + tid)


def resume_original(reader, target, opener=None, attempts=45, wait=None):
    """Open the original desktop chat, then verify its original queued invocation.
    No queue submission, new prompt, turn/start or separate writer is allowed.
    """
    import re, sys, time, subprocess
    tid = target.get('thread_id', '')
    if not re.fullmatch(r'[0-9a-fA-F-]{36}', tid):
        raise ValueError('Invalid original desktop chat identity')
    before = inspect(reader, [target])['records'][0]
    if before['status'] in ('running', 'ended'):
        return before
    open_original_chat(tid, opener)
    wait = wait or time.sleep
    for _ in range(attempts):
        result = inspect(reader, [target])['records'][0]
        if result['status'] in ('running','ended'):
            return result
        wait(1)
    return {'status':'unknown','message':'已请求打开原聊天，但未观察到对应任务启动。原队列和占用保留，没有重复派发；请检查 Codex 桌面是否可用。'}
