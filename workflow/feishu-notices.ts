import {routingOf} from './routing.ts';
import type {Store,Row} from './store.ts';
export type FeishuNotice={content:string;kind:string;key?:string;question_ids?:string[]};
function brief(value:unknown,max=100){const text=String(value||'').replace(/\/Users\/[^\s，。；]+/g,'（本地文件）').replace(/\b[0-9a-f]{40}\b/g,'（提交记录）').replace(/\s+/g,' ').trim();return text.length>max?text.slice(0,max-1)+'…':text;}
export function feishuNotice(s:Store,id:string|null,purpose:string,raw:string,timeZone='UTC'):FeishuNotice|null{
 if(purpose==='unblocked')return null;
 if(!id)return {content:raw,kind:purpose};
 const r=s.requirement(id),header=(label:string)=>`${label}｜${brief(r.title,60)}`,footer=`${id} · 可直接回复此消息`;
 if(purpose==='result'){
  const quick=routingOf(s,id).mode==='quick';const tasks=s.all('SELECT title,state FROM tasks WHERE requirement_id=?',id),review=s.one('SELECT comment FROM reviews WHERE requirement_id=? AND task_id IS NULL ORDER BY created_at DESC LIMIT 1',id);
  let output:Row={};try{output=JSON.parse(s.one("SELECT output_summary FROM runs WHERE requirement_id=? AND kind='verify_requirement' AND state='completed' ORDER BY created_at DESC LIMIT 1",id)?.output_summary||'{}');}catch{}
  const notice=output.notification_summary,valid=notice&&typeof notice.summary==='string'&&Array.isArray(notice.highlights)&&notice.highlights.length<=3&&notice.highlights.every((x:unknown)=>typeof x==='string')&&typeof notice.limitations==='string';
  const scope=String(review?.comment||'').match(/[^。！？]*(?:不代表|仅限|接受限于|尚未|待补)[^。！？]*[。！？]?/u)?.[0];
  return {kind:'result',content:[header('已完成'),quick?'快速任务已完成，执行者自检通过；未进行独立验收。':valid?brief(notice.summary,100):`本轮 ${tasks.filter(t=>t.state==='accepted').length}/${tasks.length} 项任务已通过验收。`,...(valid?notice.highlights.map((x:string)=>'• '+brief(x,80)):[]),valid&&notice.limitations?'待补：'+brief(notice.limitations,140):scope?'范围：'+brief(scope,140):'完整交付与验收范围已保存在看板。','无需操作；回复可追问交付或未覆盖项。',id].join('\n')};
 }
 if(purpose==='confirmation_receipt'){
  const count=s.one("SELECT count(*) n FROM confirmations WHERE requirement_id=? AND state='pending'",id)!.n;
  return {kind:'receipt',content:[brief(raw.split('。')[0],100)+'。',count?`还需确认 ${count} 项，可继续在本聊天回复。`:'后续按调度安排核对并继续，无需重复提交。',id].join('\n')};
 }
 if(purpose!=='attention')return {content:raw,kind:purpose};
 if(['completed','cancelled','paused'].includes(r.state)||r.archived_at||r.cancel_requested_at)return null;
 const questions=s.all("SELECT id,question,recommendation FROM confirmations WHERE requirement_id=? AND state='pending' ORDER BY created_at,id",id);
 if(questions.length){const group:Row[]=[];let size=0;for(const q of questions){const length=q.question.length+(q.recommendation||'').length;if(group.length&&(group.length>=3||size+length>600))break;group.push(q);size+=length;}return {kind:'decision',key:'questions:'+group.map(q=>q.id).sort().join(','),question_ids:group.map(q=>q.id),content:[header('需要你决定'),...group.map((q,i)=>`${i+1}. ${q.question}${q.recommendation?'\n建议（待确认）：'+q.recommendation:''}`),questions.length>group.length?`另有 ${questions.length-group.length} 项，答完本组后继续。`:null,'请按序号回复决定。',footer].filter(Boolean).join('\n')};}
 const planningQuestions=['analysis','planning'].includes(r.stage)?JSON.parse(r.analysis_json||'{}').questions||[]:[];
 if(planningQuestions.length)return {kind:'decision',key:`analysis:${r.revision}`,content:[header('需要你决定'),...planningQuestions.map((q:string,i:number)=>`${i+1}. ${q}`),'请在本聊天逐项回复。',footer].join('\n')};
 const quota=s.one("SELECT * FROM quota_resumes WHERE requirement_id=? AND status IN ('waiting','exhausted','changed') ORDER BY retry_at DESC LIMIT 1",id);
 if(quota){if(quota.status==='waiting')return {kind:'quota',key:`quota:${r.revision}:waiting`,content:[header('已安排自动续接'),'额度中断，已有成果保留。',`下次尝试：${new Intl.DateTimeFormat('zh-CN',{timeZone,hour:'2-digit',minute:'2-digit',hour12:false}).format(quota.retry_at)}`,'无需操作，系统会先核对已有交付。',id].join('\n')};if(quota.status==='changed'){const changed=s.one("SELECT created_at FROM events WHERE requirement_id=? AND type='quota.worktree_changed' ORDER BY id DESC LIMIT 1",id);if(changed&&Date.now()-changed.created_at<300000)return null;}return {kind:'blocked',key:`quota:${r.revision}:${quota.status}`,content:[header('需要处理'),quota.status==='changed'?'工作区已有变化，正在核对已有交付。':'自动续接次数已用尽，已有成果保留。',quota.status==='changed'?'若看板持续未恢复，请点击继续核对交付。':'确认额度恢复后，请点击看板中的继续流程。',id].join('\n')};}
 const active=s.one("SELECT * FROM runs WHERE requirement_id=? AND state IN ('prepared','running','waiting','needs_review') ORDER BY created_at DESC LIMIT 1",id);
 if(active?.state==='waiting'||(['prepared','running'].includes(active?.state)&&active?.host_turn_id))return null;
 if(active?.state==='needs_review'&&Date.now()-(active.finished_at||active.prepared_at||active.created_at)<300000)return null;
 const blockers=s.blockers(id);
 const reason=active?.state==='needs_review'?'原执行仍未取得可核对的结果。':blockers.length?`等待资源：${brief(blockers[0].requirement_title,50)}（${blockers[0].requirement_id}）`:/Adapter exited|Traceback|连接|状态不确定|状态待核对|原执行状态|验证状态待核对/.test(raw)?'执行连接中断，暂未取得可确认的结果。':/窗口启动未确认/.test(raw)?'责任窗口未确认启动。':brief(raw.split('\n')[0],140);
 return {kind:'blocked',content:[header('需要处理'),reason,'已有记录保留。请在原聊天补充决定，或在看板核对执行。',footer].join('\n')};
}
