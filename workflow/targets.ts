import {DatabaseSync} from 'node:sqlite';
import {readdirSync} from 'node:fs';
import {homedir} from 'node:os';
import {join} from 'node:path';
import type {Store,Row} from './store.ts';
import type {Config} from './runtime.ts';
export function targetDetail(store:Store,config:Config,id:string){
 const detail=store.detail(id);
 const runs=detail.runs.map((run:Row)=>{
  const saved=JSON.parse(run.input_json||'{}')._target;
  const locks=store.all('SELECT resource_key FROM resource_locks WHERE run_id=?',run.id).map(r=>String(r.resource_key)).filter(k=>k.startsWith('thread:'));
  const bound=[...new Set(locks.map(k=>k.slice(7)))];
  const worker=[config.coordinator,config.automation?.verifier,...config.workers].find(w=>w?.key===run.worker_key);
  const threadId=saved?.threadId||(bound.length===1?bound[0]:null);
  let name:string|null=null;
  if(threadId){let db:DatabaseSync|undefined;try{
   const home=process.env.CODEX_HOME||join(homedir(),'.codex');const file=readdirSync(home).filter(n=>/^state_\d+\.sqlite$/.test(n)).sort((a,b)=>Number(b.match(/\d+/)![0])-Number(a.match(/\d+/)![0]))[0];
   if(file){db=new DatabaseSync(join(home,file),{readOnly:true});const columns=db.prepare('PRAGMA table_info(threads)').all().map(c=>c.name);const row=db.prepare(`SELECT ${columns.includes('name')?'name,':''}title FROM threads WHERE id=?`).get(threadId);name=String(row?.name||row?.title||'')||null;}
  }catch{/* Metadata failure never blocks task inspection. */}finally{db?.close();}}
  const observed=store.one("SELECT created_at,payload_json FROM events WHERE run_id=? AND type='run.inspected' ORDER BY id DESC LIMIT 1",run.id);
  const check=observed?JSON.parse(observed.payload_json):null;
  const began=store.one("SELECT created_at FROM events WHERE run_id=? AND type='run.execution_started' ORDER BY id LIMIT 1",run.id)?.created_at;
  const progress=run.state==='needs_review'?(check?.status==='ended'?'原执行已结束，等待回收有效结果':check?.status==='running'?'原执行仍在进行，系统持续核对':'连接中断，正在核对原执行'):run.state==='waiting'?'等待目标聊天空闲':['prepared','running'].includes(run.state)?(run.host_turn_id?'正在执行':(Date.now()-(run.prepared_at||run.created_at)>300000?'窗口启动未确认，需要处理；原任务保留，不重复提交':'已提交，等待目标聊天开始')):'已收回执行结果';
  return {...run,progress,execution_started_at:began||null,last_inspected_at:observed?.created_at||null,target:{threadId,name,workerKey:run.worker_key,role:saved?.role||worker?.role||null,source:saved?'dispatch_snapshot':threadId?'resource_lock':'unknown',url:threadId?`codex://threads/${encodeURIComponent(threadId)}`:null},attention:run.state==='needs_review'?'系统正在核对原执行，取得结束证据和有效回传后自动回收；不会重复派发。':null};
 });
 const continuation=store.one("SELECT type,payload_json,created_at FROM events WHERE requirement_id=? AND type IN ('continuation.started','continuation.completed','continuation.failed') ORDER BY id DESC LIMIT 1",id);return {...detail,runs,continuation:continuation?{status:continuation.type,message:JSON.parse(continuation.payload_json).message,at:continuation.created_at}:null};
}
