import type {Store,Row} from './store.ts';
export const typeLabels:Record<string,string>={color:'配色',layout:'布局与间距',ui_style:'界面样式',copy:'文案',local_fix:'局部修复',feature:'功能开发',refactor:'重构',investigation:'调研分析',other:'其他',unclassified:'未分类'};
export function routingOf(s:Store,id:string):Row{return s.one('SELECT * FROM requirement_routing WHERE requirement_id=? ORDER BY id DESC LIMIT 1',id)||{mode:'standard',task_type:'unclassified',reason:'历史任务未分类，沿原流程执行',source:'legacy'};}
export function saveRouting(s:Store,id:string,revision:number,value:Row,source='analysis'){
 const mode=value.mode==='quick'?'quick':'standard',task_type=Object.hasOwn(typeLabels,value.task_type)&&value.task_type!=='unclassified'?value.task_type:value.task_type?'other':'unclassified';
 const risks=Array.isArray(value.risk_flags)&&value.risk_flags.every((x:unknown)=>typeof x==='string'&&x.length>0)?value.risk_flags:['风险信息不完整'];
 const safe=typeof value.reason==='string'&&value.reason.trim().length>0&&mode==='quick'&&['color','layout','ui_style','copy','local_fix'].includes(task_type)&&risks.length===0&&!value.requires_approval&&!value.has_questions;
 const finalMode=safe?'quick':'standard',reason=String(value.reason||'未提供选择依据，保守使用标准模式');
 s.write('INSERT INTO requirement_routing(requirement_id,requirement_revision,mode,task_type,reason,risk_flags_json,source,created_at) VALUES(?,?,?,?,?,?,?,?)',id,revision,finalMode,task_type,finalMode!==mode?'不符合快速任务边界；'+reason:reason,JSON.stringify(risks),source,Date.now());
 s.event(id,'routing.selected',{mode:finalMode,task_type,reason,risk_flags:risks,source,revision});return routingOf(s,id);
}
export function escalateRouting(s:Store,id:string,reason:string){const r=s.requirement(id),old=routingOf(s,id);return saveRouting(s,id,r.revision,{...old,mode:'standard',reason,risk_flags:JSON.parse(old.risk_flags_json||'[]')},'safety_escalation');}
