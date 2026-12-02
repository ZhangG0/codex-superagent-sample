#!/usr/bin/env python3
"""One local entry point; no private configuration is included in distributions."""
import argparse,http.cookiejar,json,os,plistlib,shutil,subprocess,sys,time,urllib.request,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BRIDGE=(ROOT.parent.parent if (ROOT.parent/'SKILL.md').exists() else ROOT.parent)/'feishu-codex-bridge'
def skill_source():return ROOT.parent if (ROOT.parent/'SKILL.md').exists() else ROOT.parent/'dispatcher'
LABELS=('com.zeo.local-dev-workflow','com.zeo.feishu-codex-bridge')
def run(args,**kwargs):return subprocess.run([str(x) for x in args],check=True,**kwargs)
def write_json(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp')
 if path.exists() and path.read_text()==json.dumps(data,ensure_ascii=False,indent=2):return
 if path.exists():
  backup=path.parent/'.local/config-backups';backup.mkdir(parents=True,exist_ok=True);target=backup/(path.name+'.'+str(time.time_ns()));shutil.copy2(path,target);os.chmod(target,0o600)
 with tmp.open('w') as f:os.chmod(tmp,0o600);json.dump(data,f,ensure_ascii=False,indent=2)
 os.replace(tmp,path)
def data_dir():
 if os.environ.get('WORKFLOW_DATA_DIR'):return Path(os.environ['WORKFLOW_DATA_DIR']).expanduser().resolve()
 if sys.platform=='darwin':return Path.home()/'Library/Application Support/codex-superagent-sample'
 if os.name=='nt':return Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData/Local'))/'codex-superagent-sample'
 return Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))/'codex-superagent-sample'
def python_bin():return BRIDGE/('.venv/Scripts/python.exe' if os.name=='nt' else '.venv/bin/python')
def codex_bin():
 candidates=[shutil.which('codex'),'/Applications/Codex.app/Contents/Resources/codex','/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex',str(ROOT/'.local/codex-cli/node_modules/.bin/codex')]
 return next((str(Path(x).resolve()) for x in candidates if x and Path(x).is_file()),None)
def configs():
 p=ROOT/'config.local.json'
 if not p.exists():raise RuntimeError('先运行 init，再按 QUICKSTART.md 配置本机聊天。')
 return json.loads(p.read_text()),json.loads((BRIDGE/'config.json').read_text()) if (BRIDGE/'config.json').exists() else None
def health(timeout=3):
 c,_=configs();base='http://127.0.0.1:'+str(c.get('port',4317));op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
 op.open(base+'/',timeout=timeout).close()
 return json.load(op.open(base+'/api/health',timeout=timeout))
def prepare():
 c,b=configs();py=python_bin();node=shutil.which('node')
 if not py.exists() or not node:raise RuntimeError('缺少 Node 或 Bridge 虚拟环境，请先运行 install。')
 enabled=bool(c.get('bridge',{}).get('enabled',b and b.get('workflow',{}).get('enabled')))
 c['database']=str((ROOT/c.get('database',str(data_dir()/'workflow.sqlite3'))).resolve());c['tokenFile']=str((ROOT/c.get('tokenFile',str(data_dir()/'workflow.token'))).resolve())
 c['bridge']={'enabled':enabled,'healthFile':str((BRIDGE/(b or {}).get('database','var/bridge.sqlite3')).resolve().parent/'runtime-health.json')}
 if enabled:
  b['workflow']['token_file']=str((ROOT/c.get('tokenFile',str(data_dir()/'workflow.token'))).resolve())
  b['workflow']['mode_database']=str((ROOT/c.get('database',str(data_dir()/'workflow.sqlite3'))).resolve())
  b['workflow']['url']='http://127.0.0.1:'+str(c.get('port',4317));write_json(BRIDGE/'config.json',b)
 write_json(ROOT/'config.local.json',c)
 return c,b,str(Path(node).resolve())
def install():
 if sys.version_info<(3,10):raise RuntimeError('安装依赖请使用 Python 3.10+（推荐3.12）。')
 node=shutil.which('node');npm=shutil.which('npm')
 if not node or not npm or tuple(map(int,subprocess.check_output([node,'-p','process.versions.node'],text=True).strip().split('.'))) < (24,12,0):raise RuntimeError('请先安装 Node.js 24.12+ 和 npm。')
 if not (BRIDGE/'requirements.txt').exists():raise RuntimeError('缺少同级 feishu-codex-bridge 源码。请使用完整分发包。')
 run([sys.executable,'-m','venv',BRIDGE/'.venv']);run([python_bin(),'-m','pip','install','-r',BRIDGE/'requirements.txt'])
 run([npm,'ci'],cwd=ROOT);run([npm,'run','build'],cwd=ROOT)
 # Pin the CLI queue interface used by this release. It uses the user's local login.
 cli=ROOT/'.local/codex-cli';cli.mkdir(parents=True,exist_ok=True)
 run([npm,'install','--prefix',cli,'--save-exact','@openai/codex@0.167.0'])
 queue=cli/('node_modules/.bin/codex.cmd' if os.name=='nt' else 'node_modules/.bin/codex')
 write_json(ROOT/'.local/queue-command.json',[str(queue),'queue','--resume'])
 print('依赖与界面已安装；下一步 init / configure。')
def init():
 if (ROOT/'config.local.json').exists():raise RuntimeError('已有配置，未覆盖；直接运行 doctor 或 start。')
 c=json.loads((ROOT/'config.example.json').read_text());c['command']=[str(python_bin()),str(ROOT/'codex_adapter.py')]
 # Use the actual local IANA zone where available; UTC remains portable.
 try:
  import zoneinfo
  c['timeZone']=os.environ.get('TZ') or (str(Path('/etc/localtime').resolve()).split('/zoneinfo/')[-1] if '/zoneinfo/' in str(Path('/etc/localtime').resolve()) else 'UTC');zoneinfo.ZoneInfo(c['timeZone'])
 except Exception:c['timeZone']='UTC'
 write_json(ROOT/'config.local.json',c);print('已创建本机配置，自动执行默认关闭；可以先 start 打开看板。')
def configure(a):
 c,_=configs()
 if c.get('coordinator') or c.get('workers'):raise RuntimeError('已有聊天绑定，未覆盖。请编辑现有配置或使用干净 init。')
 if a.entry_thread==a.worker_thread:raise RuntimeError('入口/独立验证与执行窗口必须分开。')
 project=a.project;root=str(Path(a.project_root).expanduser().resolve())
 if not Path(root).is_dir():raise RuntimeError('项目路径不存在。')
 entry={'key':project+'-entry','threadId':a.entry_thread,'projects':[project],'role':'需求分析与独立验证'};worker={'key':project+'-worker','threadId':a.worker_thread,'projects':[project],'resources':['repo:'+project],'role':'按已确认范围本地实施与验证'}
 c.update(coordinator=entry,workers=[worker],intake={'enabled':True},usage={'enabled':True},enabled=a.enable_execution,teams=[{'key':project,'name':project,'projects':[project],'entries':[{'source':'codex','conversationId':a.entry_thread}]}],automation={'verifier':entry,'projects':{project:{'root':root,'authorization':'管理员配置的本项目本地研发与验证；不含远程推送、部署、凭据和权限变更。','allowedSources':['codex'],'resources':['repo:'+project],'maxAttempts':3,'authorizedAfter':int(time.time()*1000)}}})
 if a.group_id:
  if not a.bot_id:raise RuntimeError('飞书接入还需要 --bot-id。')
  codex=codex_bin()
  if not codex:raise RuntimeError('未找到 Codex CLI，请先安装并登录。')
  b=json.loads((BRIDGE/'config.example.json').read_text());b.update(codex_command=[codex,'app-server','--stdio'],send_enabled=True,bot_open_id=a.bot_id,bindings=[{'chat_id':a.group_id,'thread_id':a.entry_thread,'alias':project,'project_key':project,'workflow_team_key':project,'forward_desktop_replies':False}]);b['workflow'].update(enabled=True,project_key=project,token_file=str(data_dir()/'workflow.token'),mode_database=str(data_dir()/'workflow.sqlite3'))
  queue=ROOT/'.local/codex-cli/node_modules/.bin/codex';b['codex_queue_command']=[str(queue) if queue.exists() else codex,'queue','--resume'];write_json(BRIDGE/'config.json',b)
  c['notifications']={'command':c['command']};c['teams'][0]['entries'].append({'source':'feishu','conversationId':a.group_id});c['automation']['projects'][project]['allowedSources'].append('feishu')
 write_json(ROOT/'config.local.json',c);prepare();print('已保存本机项目与聊天绑定；飞书凭据请在本机运行 feishu-setup。')
def doctor():
 c,b=configs();node=shutil.which('node')
 try:node_ok=bool(node) and tuple(map(int,subprocess.check_output([node,'-p','process.versions.node'],text=True).strip().split('.'))) >= (24,12,0)
 except (ValueError,OSError,subprocess.CalledProcessError):node_ok=False
 py_ok=python_bin().exists() and subprocess.run([python_bin(),'-c','import sys,lark_oapi;assert sys.version_info >= (3,10)'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
 checks={'node_24_12':node_ok,'bridge_python_and_sdk':py_ok,'frontend_build':(ROOT/'frontend/dist/index.html').exists(),'codex_cli':bool(codex_bin()),'entry_bound':bool(c.get('coordinator')),'worker_bound':bool(c.get('workers'))}
 if b and b.get('workflow',{}).get('enabled'):checks['feishu_credentials_file']=(BRIDGE/'var/credentials.json').exists() or bool(os.environ.get('FEISHU_APP_ID') and os.environ.get('FEISHU_APP_SECRET'))
 for k,v in checks.items():print(('OK ' if v else '缺少 ')+k)
 print('doctor 不证明真实消息收发或研发验收通过。')
 return all(checks.values())
def guard_idle():
 try:
  c,_=configs();base='http://127.0.0.1:'+str(c.get('port',4317));op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));op.open(base+'/',timeout=2).close();d=json.load(op.open(base+'/api/board',timeout=3))
 except Exception:return
 if d['runtime']['active']:raise RuntimeError('当前有执行或回收，暂不重启/停止；请等交付后再试。')
def definitions(c,b,node):
 path=os.pathsep.join(dict.fromkeys([str(Path(node).parent),str(Path(codex_bin()).parent) if codex_bin() else '',os.environ.get('PATH','/usr/bin:/bin')]))
 jobs=[(LABELS[0],ROOT,[node,str(ROOT/'server.ts'),str(ROOT/'config.local.json')])]
 if c['bridge']['enabled']:jobs.append((LABELS[1],BRIDGE,[str(python_bin()),'-m','bridge','--config',str(BRIDGE/'config.json'),'run']))
 for label,cwd,args in jobs:
  folder=ROOT/'.local/suite';folder.mkdir(parents=True,exist_ok=True)
  yield label,{'Label':label,'ProgramArguments':args,'WorkingDirectory':str(cwd),'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':15,'EnvironmentVariables':{'PATH':path,'PYTHONUNBUFFERED':'1','WORKFLOW_CONFIG':str(ROOT/'config.local.json'),'WORKFLOW_FEISHU_CONFIG':str(BRIDGE/'config.json'),**{k:os.environ[k] for k in ('FEISHU_APP_ID','FEISHU_APP_SECRET') if k in os.environ}},'StandardOutPath':str(folder/(label+'.log')),'StandardErrorPath':str(folder/(label+'.error.log'))}
def unload(domain,label):
 run(['launchctl','bootout',domain+'/'+label],stdout=subprocess.DEVNULL)
 for _ in range(50):
  if subprocess.run(['launchctl','print',domain+'/'+label],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0:return
  time.sleep(.2)
 raise RuntimeError('旧服务仍在退出，请稍后重试：'+label)
def bootstrap(domain,path):
 for _ in range(20):
  result=subprocess.run(['launchctl','bootstrap',domain,path],capture_output=True,text=True)
  if result.returncode==0:return
  time.sleep(.5)
 raise RuntimeError('服务加载失败：'+path.name+'；'+result.stderr.strip())
def start(restart=False):
 if sys.platform!='darwin':raise RuntimeError('后台托管首版支持macOS；其他系统请使用 run 前台启动（Bridge本身目前使用POSIX文件锁）。')
 c,b,node=prepare()
 if restart:guard_idle()
 elif c['bridge']['enabled']:
  try:
   if health()['bridge']['status']=='connected':print('整套服务已就绪。');return True
  except Exception:pass
 if not c['bridge']['enabled']:subprocess.run(['launchctl','bootout','gui/'+str(os.getuid())+'/'+LABELS[1]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 for label,d in definitions(c,b,node):
  path=ROOT/'.local/suite'/(label+'.plist');
  with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),'wb') as f:os.chmod(path,0o600);f.write(plistlib.dumps(d))
  domain='gui/'+str(os.getuid());loaded=subprocess.run(['launchctl','print',domain+'/'+label],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
  reload_needed=restart
  if loaded and not restart:
   try:reload_needed=(label==LABELS[0] and health()['bridge']['enabled']!=c['bridge']['enabled']) or (label==LABELS[1] and health()['bridge']['status']=='offline')
   except Exception:reload_needed=True
   if reload_needed:guard_idle()
  if loaded and reload_needed:unload(domain,label)
  if not loaded or reload_needed:bootstrap(domain,path)
  run(['launchctl','kickstart',domain+'/'+label])
 deadline=time.time()+40
 while time.time()<deadline:
  try:
   h=health()
   if not c['bridge']['enabled'] or h['bridge']['status']=='connected':print(json.dumps(h,ensure_ascii=False));return True
  except Exception:pass
  time.sleep(1)
 print('部分服务尚未就绪。请查看 status 和 .local/suite/*.error.log；看板会提示飞书离线。');return False
def foreground():
 c,b,node=prepare();children=[]
 try:
  for _,d in definitions(c,b,node):
   child=subprocess.Popen(d['ProgramArguments'],cwd=d['WorkingDirectory'],env={**os.environ,**d['EnvironmentVariables']});children.append(child)
   if len(children)==1:
    for _ in range(30):
     try:health();break
     except Exception:time.sleep(1)
    else:raise RuntimeError('Workflow未就绪，未启动Bridge。')
  while all(child.poll() is None for child in children):time.sleep(1)
  raise RuntimeError('一个子服务已退出，整套前台运行已停止。')
 except KeyboardInterrupt:pass
 finally:
  for child in children:
   if child.poll() is None:child.terminate()
  for child in children:
   try:child.wait(timeout=10)
   except subprocess.TimeoutExpired:child.kill()
def package(destination):
 dest=Path(destination).expanduser().resolve();dest.parent.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
  for repo,component in ((ROOT,'workflow'),(BRIDGE,'feishu-codex-bridge'),(skill_source(),'dispatcher')):
   if not repo.exists():continue
   files=subprocess.check_output(['git','-C',repo,'ls-files','-z']).decode().split('\0')
   for name in filter(None,files):
    p=Path(name)
    if any(x in ('.local','.venv','var','node_modules','.git','__pycache__') for x in p.parts) or p.name in ('config.json','config.local.json') or p.name.startswith('.env') or any(x in p.name.lower() for x in ('credentials','.sqlite','.pem','.key','.token')) or p.name=='com.zeo.feishu-codex-bridge.plist':continue
    if component=='dispatcher' and not (name in ('SKILL.md','LICENSE') or name.startswith(('agents/','references/'))):continue
    f=repo/p
    if f.is_file() and not f.is_symlink():z.write(f,'codex-workflow/'+component+'/'+name)
 print('源码分发包（不含本机配置、运行数据和依赖）：'+str(dest))
def main():
 p=argparse.ArgumentParser(description='统一管理本地Workflow和飞书入口');sub=p.add_subparsers(dest='command',required=True)
 for name in ('install','init','doctor','start','restart','stop','status','run','chats','feishu-setup','skill'):sub.add_parser(name)
 c=sub.add_parser('configure');c.add_argument('--project',required=True);c.add_argument('--project-root',required=True);c.add_argument('--entry-thread',required=True);c.add_argument('--worker-thread',required=True);c.add_argument('--group-id');c.add_argument('--bot-id');c.add_argument('--enable-execution',action='store_true')
 b=sub.add_parser('package');b.add_argument('--output',required=True);a=p.parse_args()
 if a.command=='install':install()
 elif a.command=='init':init()
 elif a.command=='configure':configure(a)
 elif a.command=='doctor':return 0 if doctor() else 1
 elif a.command in ('start','restart'):return 0 if start(a.command=='restart') else 1
 elif a.command=='status':
  h=health();print(json.dumps(h,ensure_ascii=False,indent=2));return 0 if not h['bridge']['enabled'] or h['bridge']['status']=='connected' else 1
 elif a.command=='stop':
  guard_idle()
  if sys.platform!='darwin':raise RuntimeError('前台运行请按Ctrl-C。')
  for label in reversed(LABELS):subprocess.run(['launchctl','bootout','gui/'+str(os.getuid())+'/'+label],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 elif a.command=='run':foreground()
 elif a.command in ('chats','feishu-setup'):
  if a.command=='feishu-setup' and not (BRIDGE/'var/credentials.json').exists() and not (os.environ.get('FEISHU_APP_ID') and os.environ.get('FEISHU_APP_SECRET')):
   import getpass
   app_id=input('本机飞书应用 App ID：').strip();secret=getpass.getpass('本机飞书应用 App Secret（隐藏输入）：').strip()
   if not app_id or not secret:raise RuntimeError('凭据为空，未保存。')
   folder=BRIDGE/'var';folder.mkdir(parents=True,exist_ok=True);os.chmod(folder,0o700);write_json(folder/'credentials.json',{'app_id':app_id,'app_secret':secret})
  try:run([python_bin(),'-m','bridge','threads' if a.command=='chats' else 'connect'],cwd=BRIDGE)
  except KeyboardInterrupt:pass
  if a.command=='feishu-setup':
   for name in ('bot.json','discovered-chats.json'):
    path=BRIDGE/'var'/name
    if path.exists():print(name+': '+path.read_text())
 elif a.command=='skill':
  source=skill_source();dest=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))/'skills/codex-superagent-sample'
  if dest.exists():raise RuntimeError('技能已存在，未覆盖；更新请使用 install-skill.py（会备份）。')
  if not (source/'SKILL.md').exists():raise RuntimeError('分发包缺少技能源码。')
  dest.mkdir(parents=True);shutil.copy2(source/'SKILL.md',dest/'SKILL.md')
  for name in ('agents','references'):
   if (source/name).exists():shutil.copytree(source/name,dest/name)
  print('技能已安装；在Codex入口使用该技能登记需求，不监听所有聊天输入。')
 elif a.command=='package':package(a.output)
 return 0
if __name__=='__main__':
 try:raise SystemExit(main())
 except (RuntimeError,ValueError,OSError,subprocess.CalledProcessError) as e:print('未完成：'+str(e),file=sys.stderr);raise SystemExit(1)
