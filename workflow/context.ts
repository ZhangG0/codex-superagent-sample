import type {Row} from './store.ts';
export function historySnapshot(detail:Row):Row{
 const {events,notifications,...context}=detail;
 return {...context,decisions:(events||[]).filter((e:Row)=>['requirement.scope_confirmed','confirmation.submitted','confirmation.reconciled'].includes(e.type)),runs:detail.runs.map(({input_json,dispatch_token,...run}:Row)=>run)};
}
export function taskContext(detail:Row,taskId?:string):Row{
 const clean=historySnapshot(detail),tasks=clean.tasks as Row[],relevant=new Set<string>(taskId?[taskId,...(tasks.find(t=>t.id===taskId)?.dependencies||[])]:tasks.map(t=>t.id));
 const latest=new Map<string,Row>();for(const run of [...clean.runs].sort((a,b)=>(b.created_at-a.created_at)||(b.attempt||0)-(a.attempt||0)))if(run.kind==='execute'&&relevant.has(run.task_id)&&!latest.has(run.task_id))latest.set(run.task_id,run);
 const reviews=new Map<string,Row>();for(const review of [...clean.reviews].sort((a,b)=>b.created_at-a.created_at))if((relevant.has(review.task_id)||(!taskId&&!review.task_id))&&!reviews.has(review.task_id))reviews.set(review.task_id,review);
 return {...clean,context_ref:`/api/requirements/${encodeURIComponent(clean.id)}/history`,tasks:tasks.map(t=>relevant.has(t.id)?t:{id:t.id,title:t.title,state:t.state,preferred_worker_key:t.preferred_worker_key,dependencies:t.dependencies}),runs:[...latest.values()],reviews:[...reviews.values()]};
}
