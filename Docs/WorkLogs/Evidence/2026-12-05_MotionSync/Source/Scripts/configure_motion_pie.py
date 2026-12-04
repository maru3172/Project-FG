"""Switch only the five recorded PIE preferences; retain the original snapshot."""
import json,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent.parent
helper=root/'Docs/WorkLogs/Evidence/2026-11-27/mcp_command.py'
instance={'refPath':'/Script/UnrealEd.Default__LevelEditorPlaySettings'}
def call(name,args):
    raw=subprocess.check_output([sys.executable,'-X','utf8',str(helper),'call_tool',json.dumps({'toolset_name':'editor_toolset.toolsets.object.ObjectTools','tool_name':name,'arguments':args})],encoding='utf-8')
    result=json.loads(raw)['result'];assert not result.get('isError'),result
    return json.loads(result['content'][0]['text'])
dedicated='--dedicated' in sys.argv
values={'PlayNetMode':'PIE_Client' if dedicated else 'PIE_ListenServer','RunUnderOneProcess':True,'PlayNumberOfClients':2 if dedicated else 3,'NewWindowWidth':640,'NewWindowHeight':480}
call('set_properties',{'instance':instance,'values':json.dumps(values)})
actual=json.loads(call('get_properties',{'instance':instance,'properties':list(values)})['returnValue'])
assert actual==values,(actual,values)
folder=root/'Saved/Codex/MotionSync';folder.mkdir(parents=True,exist_ok=True)
report={'passed':True,'dedicated_requested':dedicated,'settings':actual,'original_snapshot':'Saved/Codex/NetworkFoundation/PIESettings.json; never overwritten'}
(folder/('PIEDedicated.json' if dedicated else 'PIEListen.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report))
