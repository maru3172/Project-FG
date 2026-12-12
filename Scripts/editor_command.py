"""Run Python against this checkout's editor using its associated engine."""
import json
import sys
import time
from pathlib import Path
from dedicated_server import resolve_engine_root

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(resolve_engine_root() / 'Engine/Plugins/Experimental/PythonScriptPlugin/Content/Python'))
import remote_execution

session = remote_execution.RemoteExecution()
session.start()
try:
    limit = time.monotonic() + 15
    node = None
    while time.monotonic() < limit:
        matches = [n for n in session.remote_nodes
                   if n.get('project_name') == 'ProjectFG'
                   and Path(n.get('project_root', '')).resolve() == ROOT]
        if len(matches) > 1:
            raise RuntimeError('Multiple editors match this checkout; close the extra instance.')
        if matches:
            node = matches[0]
            break
        time.sleep(0.2)
    if not node:
        raise RuntimeError('Python endpoint not found for this checkout: ' + str(ROOT))
    session.open_command_connection(node['node_id'])
    result = session.run_command(sys.argv[1], unattended=True)
    print(json.dumps(result, ensure_ascii=False))
    if not result.get('success'):
        sys.exit(1)
finally:
    session.stop()
