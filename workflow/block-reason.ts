import type {Store,Row} from './store.ts';
import type {Config} from './runtime.ts';
export function blockReason(store:Store,config:Config,r:Row):string|null{
 if(r.archived_at||!['blocked','paused'].includes(r.state))return null;
 if(r.state==='paused')return r.cancel_requested_at?'取消已登记，等待原执行核对结束后归档。':store.one("SELECT id FROM messages WHERE requirement_id=? AND state='pending_change'",r.id)?'有待核对的需求补充，后续派发已暂停。':'需求已暂停，后续派发停止；已发出的执行仍需回收。';
 const quota=store.one("SELECT * FROM quota_resumes WHERE requirement_id=? AND status IN ('waiting','exhausted','changed') ORDER BY retry_at DESC LIMIT 1",r.id);
 if(quota){if(quota.status==='waiting')return '额度中断记录，预计 '+new Intl.DateTimeFormat('zh-CN',{timeZone:config.timeZone||'UTC',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(quota.retry_at))+' 自动接续原任务并保留未提交改动；点击继续可提前尝试一次。';if(quota.status==='exhausted')return '自动额度续接已达到3次上限；确认额度恢复后可点击继续手动尝试。';return '额度中断后工作树已有变化，已停止重复派发，后台正在核对迟到交付；点击继续可立即核对。';}
 const questions=store.all("SELECT question FROM confirmations WHERE requirement_id=? AND state='pending'",r.id);if(questions.length)return `等待你确认 ${questions.length} 项：`+questions.map(q=>q.question).join('；');
 const unresolved=store.one("SELECT error,output_summary,state FROM runs WHERE requirement_id=? AND state IN ('needs_review','failed') ORDER BY created_at DESC LIMIT 1",r.id);
 if(unresolved)return unresolved.state==='needs_review'?'原执行连接中断，系统正在核对并回收原结果；不会重复派发。':String(unresolved.output_summary||unresolved.error||'任务未通过验收，请核对执行结果。').slice(0,1000);
 const event=store.one("SELECT payload_json,type FROM events WHERE requirement_id=? AND type IN ('automation.blocked','analysis.failed','run.recovery','verification.uncertain') ORDER BY id DESC LIMIT 1",r.id);
 const payload=JSON.parse(event?.payload_json||'{}');const message=payload.message||payload.error;
 if(message==='计划超出已授权任务数量或资源范围，请核对。'){
  const tasks=store.all('SELECT resources_json FROM tasks WHERE requirement_id=?',r.id),policy=config.automation?.projects[r.project_key],reasons:string[]=[];

  if(policy){const extra=[...new Set(tasks.flatMap(t=>JSON.parse(t.resources_json) as string[]).filter(key=>!policy.resources.includes(key)))];if(extra.length)reasons.push('包含未授权资源：'+extra.join('、')+'。');}
  return reasons.join(' ')||'旧版数量限制已解除，等待重新核验当前计划的授权和资源范围。';
 }
 return message?String(message).split('\n')[0].slice(0,1000):'原执行状态待核对，请查看执行记录或核对执行状态。';
}
