import json,subprocess,sys
from pathlib import Path
root=Path('C:/ProjectFG/ProjectFG');folder=root/'Saved/Codex/NetworkFoundation'
helper=root/'Docs/WorkLogs/Evidence/2026-11-27/mcp_command.py'
instance={'refPath':'/Script/UnrealEd.Default__LevelEditorPlaySettings'}
def call(name,args):
    raw=subprocess.check_output([sys.executable,'-X','utf8',str(helper),'call_tool',json.dumps({'toolset_name':'editor_toolset.toolsets.object.ObjectTools','tool_name':name,'arguments':args})],encoding='utf-8')
    result=json.loads(raw)['result'];assert not result.get('isError'),result
    return json.loads(result['content'][0]['text'])
keys=['PlayNetMode','RunUnderOneProcess','PlayNumberOfClients','NewWindowWidth','NewWindowHeight']
old=json.loads(call('get_properties',{'instance':instance,'properties':keys})['returnValue'])
path=folder/'PIESettings.json'
if not path.exists():path.write_text(json.dumps(old,indent=2)+'\n',encoding='utf-8')
values=json.loads(path.read_text()) if '--restore' in sys.argv else {'PlayNetMode':'PIE_ListenServer','RunUnderOneProcess':True,'PlayNumberOfClients':3,'NewWindowWidth':640,'NewWindowHeight':480}
call('set_properties',{'instance':instance,'values':json.dumps(values)})
actual=json.loads(call('get_properties',{'instance':instance,'properties':keys})['returnValue'])
assert actual==values,(actual,values)
print(json.dumps({'passed':True,'restored':'--restore' in sys.argv,'settings':actual}))
