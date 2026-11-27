import json,sys,urllib.request
headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
initialize={'jsonrpc':'2.0','id':0,'method':'initialize','params':{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'ProjectFG validation','version':'1'}}}
with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/mcp',data=json.dumps(initialize).encode(),headers=headers)) as response:
    response.read()
    if response.headers.get('Mcp-Session-Id'):headers['Mcp-Session-Id']=response.headers['Mcp-Session-Id']
headers['MCP-Protocol-Version']='2025-11-25'
payload={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':sys.argv[1],'arguments':json.loads(sys.argv[2]) if len(sys.argv)>2 else {}}}
request=urllib.request.Request('http://127.0.0.1:8000/mcp',data=json.dumps(payload).encode(),headers=headers)
with urllib.request.urlopen(request,timeout=1200) as response:
    result=json.loads(response.read())
if len(sys.argv)>3:
    import base64
    from pathlib import Path
    def find_image(value):
        if isinstance(value,dict):
            if 'data' in value and ('mimeType' in value or value.get('type')=='image'):return value
            for child in value.values():
                found=find_image(child)
                if found:return found
        if isinstance(value,list):
            for child in value:
                found=find_image(child)
                if found:return found
        if isinstance(value,str) and value.startswith(('{','[')):
            try:return find_image(json.loads(value))
            except ValueError:pass
    picture=find_image(result)
    if not picture:raise RuntimeError(str(result)[:1500])
    Path(sys.argv[3]).write_bytes(base64.b64decode(picture['data']))
    print('Image saved: '+sys.argv[3])
else:print(json.dumps(result,ensure_ascii=False))
