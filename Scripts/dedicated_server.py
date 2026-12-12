"""Local developer cluster: three independent Unreal dedicated servers, no listen host."""
import argparse,ctypes,json,os,secrets,shutil,socket,subprocess,sys,threading,time
from datetime import datetime
from pathlib import Path
from local_session_service import make_server

ROOT=Path(__file__).resolve().parent.parent
STATE=ROOT/'Saved/DedicatedServer';ACTIVE=STATE/'Active.json'

def resolve_engine_root(engine_root=None):
    command=[shutil.which('pwsh.exe') or 'powershell.exe','-NoProfile','-File',str(ROOT/'Scripts/Resolve-Engine.ps1')]
    if engine_root:command+=['-EngineRoot',str(engine_root)]
    return Path(subprocess.check_output(command,encoding='utf-8',creationflags=subprocess.CREATE_NO_WINDOW).strip())
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
    for attempt in range(10):
        try:tmp.replace(path);return
        except PermissionError:
            if attempt==9:raise
            time.sleep(.002)
def read(path):
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return {}
def alive(pid):
    if not pid:return False
    kernel=ctypes.windll.kernel32;kernel.OpenProcess.restype=ctypes.c_void_p
    handle=kernel.OpenProcess(0x1000,False,int(pid))
    if not handle:return False
    value=ctypes.c_ulong();kernel.GetExitCodeProcess(ctypes.c_void_p(handle),ctypes.byref(value));kernel.CloseHandle(ctypes.c_void_p(handle))
    return value.value==259
def active():
    data=read(ACTIVE)
    if data:
        path=Path(data['run_dir']).resolve();assert path.is_relative_to(STATE.resolve())
    return data
def hidden():
    startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
    return startup
def serve(args):
    folder=Path(args.run_dir).resolve();assert folder.is_relative_to(STATE.resolve())
    roles=[];http=None;key=secrets.token_urlsafe(32);status={'state':'starting','manager_pid':os.getpid(),'run_dir':str(folder),'mode':'UnrealEditor -server (uncooked dedicated development)','server_ports':[args.base_port+i for i in range(3)],'session_port':args.session_port,'nodes':[],'verify_hooks':args.verify_hooks}
    write(ACTIVE,status);write(folder/'Environment.json',status)
    try:
        for port in status['server_ports']:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:probe.bind(('127.0.0.1',port))
        http=make_server(key,args.session_port);worker=threading.Thread(target=http.serve_forever,daemon=True);worker.start()
        exe=Path(args.engine_root)/'Engine/Binaries/Win64/UnrealEditor.exe';assert exe.is_file(),exe
        ports=','.join(map(str,status['server_ports']))
        common=[str(ROOT/'ProjectFG.uproject'),'-NoSplash','-unattended',
          '-DisablePlugins=EditorToolset,ToolsetRegistry,MCPClientToolset,ModelContextProtocol',
          '-LogCmds=LogNet Warning,LogGlobalStatus Warning,LogWorld Warning,LogLoad Warning,LogHandshake Warning,LogHttp Warning',
          '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False']
        common+=['-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False']
        def spawn(role,entry,extra,server=False):
            env=os.environ.copy()
            for name in ['FG_LOCAL_SESSION_KEY','FG_LOCAL_SESSION_PORT']:env.pop(name,None)
            env.update(FG_DEDICATED_ROLE=role,FG_DEDICATED_RUN_DIR=str(folder),FG_DEDICATED_VERIFY='1' if args.verify_hooks else '0')
            if server:env.update(FG_LOCAL_SESSION_KEY=key,FG_LOCAL_SESSION_PORT=str(args.session_port))
            command=[str(exe),common[0],entry]+common[1:]+extra+['-abslog='+str(folder/(role+'.log'))]
            if server or args.verify_hooks:
                script=(ROOT/'Scripts/dedicated_node.py').as_posix()
                command+=['-EnablePython',"-ExecCmds=t.MaxFPS 60,py exec(open("+repr(script)+").read())"]
            else:command+=['-DisablePython']
            child=subprocess.Popen(command,env=env,cwd=ROOT,startupinfo=hidden() if server or args.verify_hooks else None,
              creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            roles.append((role,child));status['nodes'].append({'role':role,'pid':child.pid,'kind':'dedicated_server' if server else 'game_client'})
            write(ACTIVE,status);write(folder/'Environment.json',status)
        for index,port in enumerate(status['server_ports']):
            spawn('region'+str(index+1),f'/Game/World/Prototype/Levels/Lvl_Region{index+1:02d}',
                  ['-server','-nullrhi','-NoSound',f'-port={port}','-multihome=127.0.0.1','-FGLocalRegionPorts='+ports],True)
        limit=time.monotonic()+150
        while True:
            assert not any(p.poll() is not None for _,p in roles),'A region process exited; inspect task-owned run logs'
            probes=[read(folder/('region'+str(i)+'.status.json')) for i in range(1,4)]
            if all(p.get('passed') and p.get('dedicated') and p.get('local_controllers')==0 for p in probes):break
            assert time.monotonic()<limit,'Dedicated server readiness timed out'
            if (folder/'Stop').exists():return
            time.sleep(.25)
        for index in range(args.clients):
            extra=['-game','-windowed','-ResX=1280','-ResY=720','-WinX='+str(80+index*70),'-WinY='+str(60+index*50)]
            if args.verify_hooks:extra+=['-NoSound']+([] if args.render_clients else ['-nullrhi'])
            spawn('client'+str(index+1),f'127.0.0.1:{args.base_port}?Name=FGPlayer{index+1}',extra)
        status['state']='ready';status['servers_ready']=True;write(ACTIVE,status);write(folder/'Environment.json',status)
        while not (folder/'Stop').exists():
            assert not any(p.poll() is not None for role,p in roles if role.startswith('region')),'A region server exited'
            time.sleep(.5)
    except Exception as error:
        status['state']='failed';status['error']=str(error);write(folder/'Failure.json',{'passed':False,'error':str(error)})
    finally:
        if http:http.shutdown();http.server_close()
        for _,child in roles:
            if child.poll() is None:child.terminate()
        for _,child in roles:
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        import re
        for path in folder.glob('*.log'):
            text=path.read_text(encoding='utf-8-sig',errors='replace').replace(key,'<redacted>')
            path.write_text(re.sub(r'FGTransfer=[^?\s\"\x27]+','FGTransfer=<redacted>',text),encoding='utf-8')
        status['state']='failed' if status['state']=='failed' else 'stopped'
        status['all_owned_processes_closed']=all(child.poll() is not None for _,child in roles)
        write(ACTIVE,status);write(folder/'EnvironmentClosed.json',{'passed':status['all_owned_processes_closed'],'state':status['state'],'user_editor_untouched':True,'session_memory_discarded':True})
        write(folder/'Environment.json',status)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['start','serve','status','stop'])
    p.add_argument('--engine-root');p.add_argument('--clients',type=int,default=1,choices=range(0,5))
    p.add_argument('--base-port',type=int,default=17771);p.add_argument('--session-port',type=int,default=17891)
    p.add_argument('--verify-hooks',action='store_true');p.add_argument('--render-clients',action='store_true');p.add_argument('--run-dir');args=p.parse_args()
    assert 1024<=args.base_port<=65533 and 1024<=args.session_port<=65535 and args.session_port not in range(args.base_port,args.base_port+3)
    if args.action=='serve':serve(args);return
    data=active()
    if args.action=='status':
        print(json.dumps(dict(data,manager_running=alive(data.get('manager_pid'))),indent=2));return
    if args.action=='stop':
        if not data or not alive(data.get('manager_pid')):print('No dedicated cluster is running');return
        (Path(data['run_dir'])/'Stop').touch();print('Stop requested for this cluster only');return
    assert not data or not alive(data.get('manager_pid')),'A managed cluster already exists; use status/stop'
    args.engine_root=str(resolve_engine_root(args.engine_root))
    folder=STATE/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3));folder.mkdir(parents=True)
    command=[sys.executable,'-X','utf8',str(Path(__file__).resolve()),'serve','--engine-root',args.engine_root,'--clients',str(args.clients),'--base-port',str(args.base_port),'--session-port',str(args.session_port),'--run-dir',str(folder)]
    if args.verify_hooks:command+=['--verify-hooks']
    if args.render_clients:command+=['--render-clients']
    manager=subprocess.Popen(command,cwd=ROOT,startupinfo=hidden(),creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    print(json.dumps({'manager_pid':manager.pid,'run_dir':str(folder),'state':'starting','client_endpoint':f'127.0.0.1:{args.base_port}'}))
if __name__=='__main__':main()
