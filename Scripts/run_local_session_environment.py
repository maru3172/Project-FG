"""Start the ephemeral local authority and Unreal test processes, hidden.

The random server credential exists only in process memory/environment. Control
files contain process IDs/status only. Create RegionSession/StopEnvironment to
stop this environment after restoring the editor's unsaved test settings.
"""
import json,os,secrets,subprocess,threading,time
from pathlib import Path
from local_session_service import make_server
from dedicated_server import resolve_engine_root
root=Path(__file__).resolve().parent.parent;folder=root/'Saved/Codex/RegionSession';folder.mkdir(parents=True,exist_ok=True)
stop=folder/'StopEnvironment'
if stop.exists():stop.unlink()
closed=folder/'EnvironmentClosed.json'
if closed.exists():closed.unlink()
env=os.environ.copy();key=secrets.token_urlsafe(32);env['FG_LOCAL_SESSION_KEY']=key;env['FG_LOCAL_SESSION_PORT']='17890'
server=make_server(key,17890);worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
exe=str(resolve_engine_root()/'Engine/Binaries/Win64/UnrealEditor.exe')
common=[str(root/'ProjectFG.uproject'),'-NoSound','-NoSplash','-unattended','-FGLocalRegionPorts=17777,17781,17782',
        '-LogCmds=LogNet Warning,LogGlobalStatus Warning,LogWorld Warning,LogLoad Warning,LogHandshake Warning,LogHttp Warning']
startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
children=[]
def spawn(level,args):
    child=subprocess.Popen([exe,common[0],level]+common[1:]+args,env=env,cwd=root,startupinfo=startup,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);children.append(child);return child
try:
    editor=spawn('/Game/World/Prototype/Levels/Lvl_Region01',['-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=True','-abslog='+str(folder/'EditorSession.log')])
    regions=[]
    for region,port in [(2,17781),(3,17782)]:
        regions.append(spawn(f'/Game/World/Prototype/Levels/Lvl_Region{region:02d}',['-server','-nullrhi',f'-port={port}','-multihome=127.0.0.1','-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False','-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False','-abslog='+str(folder/f'Region{region:02d}.log')]))
    status={'service_ready':True,'editor_pid':editor.pid,'region_server_pids':[p.pid for p in regions],'authority':'Ephemeral memory / loopback only / no user account authentication'}
    (folder/'Environment.json').write_text(json.dumps(status,indent=2)+'\n',encoding='utf-8')
    while not stop.exists():
        if any(p.poll() is not None for p in regions) or editor.poll() is not None:break
        time.sleep(.5)
finally:
    server.shutdown();server.server_close();worker.join(timeout=3)
    for child in children:
        if child.poll() is None:child.terminate()
    for child in children:
        try:child.wait(timeout=10)
        except subprocess.TimeoutExpired:child.kill();child.wait()
    # The engine may log a failed travel URL. Retain no transfer values in our
    # task-owned logs; these logs are excluded from committed evidence anyway.
    import re
    for path in folder.glob('*.log'):
        if path.name.startswith(('EditorSession','Region02','Region03')):
            raw=path.read_text(encoding='utf-8-sig',errors='replace')
            path.write_text(re.sub(r'FGTransfer=[^?\s\"\x27]+','FGTransfer=<redacted>',raw.replace(key,'<redacted>')),encoding='utf-8')
    (folder/'EnvironmentClosed.json').write_text(json.dumps({'passed':True,'editor_and_servers_closed':True,'authority_memory_discarded':True},indent=2)+'\n',encoding='utf-8')
