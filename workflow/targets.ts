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
  return {...run,target:{threadId,name,workerKey:run.worker_key,role:saved?.role||worker?.role||null,source:saved?'dispatch_snapshot':threadId?'resource_lock':'unknown',url:threadId?`codex://threads/${encodeURIComponent(threadId)}`:null},attention:run.state==='needs_review'?'执行结果尚未确认；暂停不会结束已派发的工作。请打开目标聊天，核对原指令与最终结果。':null};
 });
 return {...detail,runs};
}
