import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Store} from '../store.ts';
import {Runtime,type Config} from '../runtime.ts';
import {scheduleQuota} from '../quota-resume.ts';
function fixture(){
 const dir=mkdtempSync(join(tmpdir(),'quota-delivery-')),s=new Store(':memory:');
 const git=(path:string,...args:string[])=>execFileSync('git',['-C',path,...args],{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
 git(dir,'init','-b','main');git(dir,'config','user.name','Test');git(dir,'config','user.email','test@example.invalid');writeFileSync(join(dir,'a'),'base');git(dir,'add','.');git(dir,'commit','-m','base');const base=git(dir,'rev-parse','HEAD'),wt=join(dir,'work');git(dir,'worktree','add',wt,'-b','codex/task');
 const id=s.ingest({source:'codex',source_message_id:'m',conversation_id:'entry',sender_id:'u',project_key:'demo',content:'task'}).message!.requirement_id;
 s.analysis(id,{revision:1,title:'task',goal:'implement',scope:'local',acceptance:['works'],questions:[]});s.plan(id,{revision:2,tasks:[{key:'a',title:'task',deliverable:'result',acceptance:['works'],resources:['repo:demo']}]});s.approve(id,3);s.action(id,'pause');s.bindIntegration(id,{project_root:dir,worktree:wt,branch:'codex/task',base_commit:base});s.action(id,'resume');
 const worker={key:'dev',threadId:'thread',projects:['demo']},run=s.claim([worker])!,input=JSON.parse(run.input_json);input._target={threadId:'thread'};s.write('UPDATE runs SET input_json=? WHERE id=?',JSON.stringify(input),run.id);s.started(run.id,run.dispatch_token,'original');s.report(run.id,run.dispatch_token,{outcome:'failed',summary:'quota',evidence:['host quota ended']});scheduleQuota(s,run.id,Date.now()+60000,'quota');
 writeFileSync(join(wt,'a'),'completed');git(wt,'add','.');git(wt,'commit','-m','completed');s.write("UPDATE quota_resumes SET status='changed'");
 const delivery={branch:'codex/task',worktree:wt,commit:git(wt,'rev-parse','HEAD')};
 const proof={id:run.id,status:'ended',evidence:'original ended; durable return available',result:{outcome:'completed',summary:'implemented',evidence:['actual checks'],delivery}};
 const calls:any[]=[],runtime=new Runtime(s,{enabled:true,concurrency:1,workers:[worker]} as Config,{invoke:async x=>{calls.push(x);return {records:[proof]};}});
 return {s,id,run,proof,runtime,calls,close(){runtime.stop();s.close();rmSync(dir,{recursive:true,force:true});}};
}
test('continue recovers completed late quota delivery despite changed fingerprint, without rerunning development',async()=>{const f=fixture();try{await f.runtime.continueRequirement(f.id);assert.equal(f.s.one('SELECT state FROM runs WHERE id=?',f.run.id)!.state,'review');assert.equal(f.s.one('SELECT status FROM quota_resumes')!.status,'consumed');assert.equal(f.s.all('SELECT * FROM runs').length,1);assert.deepEqual(f.calls.map(x=>x.kind),['inspect']);assert.equal(f.s.task(f.run.task_id).state,'review');assert.ok(f.s.one("SELECT id FROM events WHERE type='quota.result_recovered'"));assert.equal(await f.runtime.recoverQuotaDelivery(f.run.id),false);}finally{f.close();}});
test('late quota recovery requires ended execution, matching delivery, no pending changes and no locks',async()=>{const f=fixture();try{f.proof.status='running';assert.equal(await f.runtime.recoverQuotaDelivery(f.run.id),false);f.proof.status='ended';f.proof.result.delivery.branch='main';await assert.rejects(f.runtime.recoverQuotaDelivery(f.run.id),/分支/);assert.equal(f.s.one('SELECT state FROM runs')!.state,'failed');assert.equal(f.s.one('SELECT status FROM quota_resumes')!.status,'changed');f.proof.result.delivery.branch='codex/task';f.s.action(f.id,'pause');assert.equal(await f.runtime.recoverQuotaDelivery(f.run.id),false);f.s.action(f.id,'resume');f.s.write('INSERT INTO resource_locks VALUES(?,?,?,?,?)','repo:demo',f.run.id,Date.now(),Date.now(),'other owner');assert.equal(await f.runtime.recoverQuotaDelivery(f.run.id),false);assert.equal(f.s.all('SELECT * FROM runs').length,1);}finally{f.close();}});
test('scheduler polls changed quota deliveries before any development retry',async()=>{const f=fixture();try{await f.runtime.tick();assert.equal(f.s.one('SELECT state FROM runs')!.state,'review');assert.deepEqual(f.calls.map(x=>x.kind),['inspect']);assert.equal(f.s.all('SELECT * FROM runs').length,1);}finally{f.close();}});
