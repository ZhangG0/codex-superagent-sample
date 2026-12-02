import type {Store,Row} from './store.ts';
import type {Config} from './runtime.ts';
import {blockReason} from './block-reason.ts';
import {scheduleAllowed} from './teams.ts';
export function progressSummary(s:Store,c:Config,r:Row,enabled:boolean){
 const live=s.one("SELECT state,host_turn_id FROM runs WHERE requirement_id=? AND state IN ('prepared','running','waiting','needs_review') ORDER BY created_at DESC LIMIT 1",r.id);
 const activity=['completed','cancelled'].includes(r.state)||r.archived_at?'idle':live?.state==='running'&&live.host_turn_id?'running':live?.state==='needs_review'?'unknown':'idle';
 const result=(action:string,next:string,extra:Row={})=>({activity,action,next,owner:null,reason:null,retry_at:null,...extra});
 if(r.archived_at)return result('已归档','恢复到看板后可查看处理入口');
 if(r.state==='completed')return result('验收已完成','查看结果与未覆盖项');
 if(r.state==='cancelled')return result('已取消','已保留历史记录与产物');
 if(r.cancel_requested_at)return result('正在取消','核对原执行结束后自动归档');
 if(r.state==='paused')return result('已暂停','点击继续，先核对原执行再恢复调度',{reason:blockReason(s,c,r)});
 const questions=s.one("SELECT count(*) n FROM confirmations WHERE requirement_id=? AND state='pending'",r.id)!.n;
 if(questions)return result(`等待你确认 ${questions} 项`,'在原聊天回复具体决定',{owner:'你',reason:blockReason(s,c,r)});
 const dispatchPaused=!enabled||!scheduleAllowed(s,c,r.id);
 const run=s.one("SELECT * FROM runs WHERE requirement_id=? AND state IN ('prepared','running','waiting','needs_review') ORDER BY created_at DESC LIMIT 1",r.id);
 if(run){const snapshot=JSON.parse(run.input_json||'{}')._target,worker=[c.coordinator,c.automation?.verifier,...c.workers].find(w=>w?.key===run.worker_key),owner=snapshot?.role||worker?.role||run.worker_key;const extras={owner,run_id:run.id,task_id:run.task_id,thread_id:snapshot?.threadId||null};
  if(run.state==='needs_review')return result('正在核对原执行','取得有效回传后自动回收',{...extras,reason:'执行连接中断，不会重复派发'});
  if(run.state==='waiting')return result('等待责任窗口空闲','窗口空闲后自动提交原任务',{...extras,reason:run.error});
  if(!run.host_turn_id)return result('等待窗口启动','系统核对启动状态，不重复提交',extras);
  const action=run.kind==='verify_requirement'?'整体验收中':run.kind==='verify_task'?'独立验收中':run.kind==='analyze'?'分析与拆分中':'执行中';
  const task=run.task_id?s.task(run.task_id):null;return result(action,dispatchPaused?'当前结果回收后等待恢复调度':run.kind.startsWith('verify_')?'通过后继续流程；发现问题自动返修':'交付后进入独立验收',{...extras,task_title:task?.title});
 }
 if(dispatchPaused)return result(!enabled?'全局调度已暂停':'团队调度已暂停',!enabled?'开启全局调度后继续':'恢复团队调度或工作流后继续');
 const quota=s.one("SELECT * FROM quota_resumes WHERE requirement_id=? AND status IN ('waiting','changed','exhausted') ORDER BY retry_at DESC LIMIT 1",r.id);
 if(quota)return result(quota.status==='changed'?'核对已有交付':quota.status==='exhausted'?'自动续接次数已用尽':'等待自动续接',quota.status==='exhausted'?'确认可继续后点击继续':'先检查已有交付，再决定是否续接',{reason:blockReason(s,c,r),retry_at:quota.status==='waiting'?quota.retry_at:null});
 const blockers=s.blockers(r.id);if(blockers.length)return result('等待资源','占用释放后自动继续',{reason:`${blockers[0].requirement_title} · ${blockers[0].task_title||'分析或验证'}`});
 if(r.state==='blocked')return result('需要处理','打开详情查看原因并处理',{reason:blockReason(s,c,r)});
 return result(r.stage==='verification'?'等待整体验收':r.stage==='planning'?'等待计划确认':'等待后续调度',r.stage==='planning'?'确认当前计划后开始执行':'后台自动领取符合条件的步骤');
}
