import {execFileSync} from 'node:child_process';
import {realpathSync} from 'node:fs';
import {relative,isAbsolute} from 'node:path';
import {WorkflowError,type Row} from './store.ts';
function git(path:string,...args:string[]){return execFileSync('git',['-C',path,...args],{encoding:'utf8',timeout:10000,stdio:['ignore','pipe','pipe']}).trim();}
export function integrationSnapshot(binding:Row,allowDirty=false):Row{
 try{
  const root=realpathSync(binding.project_root),worktree=realpathSync(binding.worktree),rel=relative(root,worktree);
  if(!rel||rel==='..'||rel.startsWith('../')||isAbsolute(rel))throw new Error('工作树须位于项目根目录内的独立子目录');
  if(realpathSync(git(root,'rev-parse','--git-common-dir').startsWith('/')?git(root,'rev-parse','--git-common-dir'):root+'/'+git(root,'rev-parse','--git-common-dir'))!==realpathSync(git(worktree,'rev-parse','--git-common-dir')))throw new Error('工作树不属于原仓库');
  const branch=git(worktree,'branch','--show-current');if(branch!==binding.branch||['main','master'].includes(branch))throw new Error('需求集成分支不匹配');
  if(!/^[0-9a-f]{40}$/.test(binding.base_commit))throw new Error('基线必须为完整提交标识');
  git(worktree,'merge-base','--is-ancestor',binding.base_commit,'HEAD');
  if(!allowDirty&&git(worktree,'status','--porcelain'))throw new Error('需求工作树有未提交改动，请先交接');
  return {...binding,head_commit:git(worktree,'rev-parse','HEAD')};
 }catch(e){throw new WorkflowError('需求集成基线不可用：'+(e instanceof WorkflowError?e.message:e instanceof Error?e.message:'核对失败'));}
}
export function reconcileDelivery(binding:Row,delivery:Row):Row{
 const live=integrationSnapshot(binding);
 if(!delivery||typeof delivery.commit!=='string')throw new WorkflowError('交付元信息缺少 delivery.commit');
 if(delivery.branch!==live.branch||delivery.worktree!==live.worktree)throw new WorkflowError('交付元信息分支或工作树与绑定不匹配');
 if(!/^[0-9a-f]{40}$/.test(delivery.commit))throw new WorkflowError('交付元信息提交号必须是完整SHA');
 try{git(live.worktree,'merge-base','--is-ancestor',delivery.commit,live.head_commit);}catch{throw new WorkflowError('交付元信息提交不是当前HEAD的祖先，不能自动补正');}
 return {...live,reported_commit:delivery.commit,reconciled:delivery.commit!==live.head_commit};
}
