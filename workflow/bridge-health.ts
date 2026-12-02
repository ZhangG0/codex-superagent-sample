import {readFileSync} from 'node:fs';
export function bridgeHealth(config?:{enabled:boolean;healthFile:string},now=Date.now()){
 if(!config?.enabled)return {enabled:false,status:'disabled',label:'飞书未启用'};
 try{const h=JSON.parse(readFileSync(config.healthFile,'utf8'));if(typeof h.heartbeat_at!=='number'||now-h.heartbeat_at>20000||h.heartbeat_at>now+5000||!Number.isInteger(h.pid)||h.pid<=0)throw Error();process.kill(h.pid,0);if(h.state==='connected')return {enabled:true,status:'connected',label:'飞书连接在线'};return {enabled:true,status:h.state==='connecting'?'connecting':'offline',label:h.state==='connecting'?'飞书连接中':'飞书接收不可用'};}catch{return {enabled:true,status:'offline',label:'飞书接收不可用'};}
}
