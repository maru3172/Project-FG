"""Execute both changed HUD BeginPlay paths in one minimal dedicated world."""
import json
import sys
from pathlib import Path
import time

HERE = Path('C:/ProjectFG/EngineUpgrade/Docs/WorkLogs/Evidence/2026-12-12_EngineUpgrade')
RESULT = HERE/'ServerFontProbe.json'

if 'unreal' in sys.modules:
    import unreal as u
    import traceback

    def tick(dt):
        world = u.find_object(None, '/Engine/Maps/Entry.Entry')
        if not world or u.GameplayStatics.get_time_seconds(world)<1:
            return True
        try:
            assert u.SystemLibrary.is_dedicated_server(world)
            actors=[]
            for cls, prop in ((u.ShooterFeedbackHUD,'NumberFont'), (u.FGWorldHUD,'MapFont')):
                transform=u.Transform()
                actor=u.get_default_object(u.GameplayStatics).call_method('BeginDeferredActorSpawnFromClass',args=(world,cls,transform,u.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN,None,u.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT))
                actor=u.get_default_object(u.GameplayStatics).call_method('FinishSpawningActor',args=(actor,transform,u.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT))
                assert actor and actor.get_editor_property(prop) is None
                actors.append(actor.get_class().get_name())
            data={'passed':True,'dedicated':True,'actors':actors,
                  'world':world.get_path_name(),'world_time':u.GameplayStatics.get_time_seconds(world),
                  'criterion':'Spawn/finish both HUDs after world BeginPlay; fonts remain unset on dedicated server; inspect runtime errors separately'}
        except Exception:
            data={'passed':False,'error':traceback.format_exc()}
        RESULT.write_text(json.dumps(data,indent=2),encoding='utf-8')
        u.SystemLibrary.execute_console_command(world,'quit')
        return False
    u._fg_font_probe_ticker=u.register_ticker_callback(tick,.1)
else:
    import ctypes
    import re
    import subprocess
    import sys
    root=HERE.parents[3]
    sys.path.insert(0,str(root/'Scripts'))
    from dedicated_server import resolve_engine_root
    class Memory(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ('total','available','total_page','available_page','total_virtual','available_virtual','available_extended')]
    def available():
        memory=Memory();memory.length=ctypes.sizeof(memory)
        assert ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
        return memory.available/1024**3
    assert available()>=4,'Insufficient free RAM before launch'
    code="exec(open("+repr(Path(__file__).as_posix())+").read())"
    log=HERE/'ServerFontProbe.log'
    command=[str(resolve_engine_root()/'Engine/Binaries/Win64/UnrealEditor-Cmd.exe'),str(root/'ProjectFG.uproject'),
      '/Engine/Maps/Entry?game=/Script/Engine.GameModeBase','-server','-nullrhi','-NoSound','-unattended','-NoSplash',
      '-port=17781','-multihome=127.0.0.1','-EnablePython',
      '-DisablePlugins=EditorToolset,ToolsetRegistry,MCPClientToolset,ModelContextProtocol',
      '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False',
      '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False',
      '-abslog='+str(log),'-ExecCmds=t.MaxFPS 30,py '+code]
    child=subprocess.Popen(command,cwd=root,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    receipt={'pid':child.pid,'command':command,'minimum_free_gib':available(),'source':'SourceCandidate07.json'}
    try:
        deadline=time.monotonic()+120
        while child.poll() is None:
            receipt['minimum_free_gib']=min(receipt['minimum_free_gib'],available())
            assert receipt['minimum_free_gib']>=4,'Free RAM crossed 4GiB limit'
            assert time.monotonic()<deadline,'Minimal dedicated font probe timed out'
            time.sleep(.5)
        receipt['exit_code']=child.returncode
        receipt['probe']=json.loads(RESULT.read_text())
        errors=[line for line in log.read_text(encoding='utf-8',errors='replace').splitlines()
                if re.search(r'\bError:|\bFatal:|Assertion failed|Ensure condition failed',line)]
        receipt['error_lines']=len(errors)
        receipt['passed']=child.returncode==0 and receipt['probe']['passed'] and not errors
    except Exception as error:
        receipt.update(passed=False,error=str(error))
    finally:
        if child.poll() is None:
            child.terminate();child.wait(timeout=10)
        receipt['owned_process_closed']=child.poll() is not None
        (HERE/'ServerFontValidation.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps(receipt))
