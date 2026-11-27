import sys, time, json
sys.path.insert(0, r'C:\Program Files\Epic Games\UE_5.8\Engine\Plugins\Experimental\PythonScriptPlugin\Content\Python')
import remote_execution
session = remote_execution.RemoteExecution()
session.start()
try:
    limit = time.monotonic()+8
    node = None
    while time.monotonic()<limit:
        node = next((n for n in session.remote_nodes if n.get('project_name')=='ProjectFG'),None)
        if node: break
        time.sleep(0.2)
    if not node: raise RuntimeError('ProjectFG Python endpoint not found: '+str(session.remote_nodes))
    session.open_command_connection(node['node_id'])
    result = session.run_command(sys.argv[1],unattended=True)
    print(json.dumps(result,ensure_ascii=False))
    if not result.get('success'): sys.exit(1)
finally:
    session.stop()
