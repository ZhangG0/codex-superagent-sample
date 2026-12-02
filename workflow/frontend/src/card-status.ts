import {states} from './api.ts';
import type {Requirement,QueueTask} from './types.ts';
export function currentTask(r:Pick<Requirement,'id'|'state'>,queue:QueueTask[]){const tasks=queue.filter(t=>t.requirement_id===r.id);return ['running','needs_review','review',...(r.state==='blocked'?['failed']:[])].map(state=>tasks.find(t=>t.state===state)).find(Boolean);}
export function cardStatus(r:Pick<Requirement,'id'|'state'|'stage'|'cancel_requested_at'|'archived_at'|'startup_status'|'blockers'|'wait_reasons'|'wait_reason'|'quota_retry_at'>,queue:QueueTask[]=[]){
 if(r.cancel_requested_at&&!r.archived_at&&!['completed','cancelled'].includes(r.state))return '取消待核对';
 if(r.state==='blocked'&&r.quota_retry_at)return '等待自动续接';
 if(['paused','blocked','completed','cancelled'].includes(r.state))return states[r.state]||r.state;
 const task=currentTask(r,queue);
 if(task?.state==='needs_review')return '待核对';
 if(r.startup_status)return r.startup_status;
 if(task?.state==='running')return '执行中';
 if(task?.state==='review')return '待验收';
 if(r.blockers?.length)return '等待资源';
 if(r.wait_reason)return '等待会话';
 if(r.state==='running'&&r.wait_reasons?.length)return '等待前置任务';
 return states[r.state]||r.state;
}
