"""Freeze selected evidence without engine config, raw logs or transfer credentials."""
import ast,hashlib,json,re,shutil,subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
root=Path(__file__).resolve().parent.parent
saved=root/'Saved/Codex/DedicatedServer';dest=root/'Docs/WorkLogs/Evidence/2026-12-05_DedicatedServer'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    final=json.loads((saved/'Runtime_Final2.json').read_text(encoding='utf-8'))
    closed=json.loads((saved/'Cleanup.json').read_text(encoding='utf-8-sig'))
    normal=json.loads((saved/'NormalLaunch.json').read_text(encoding='utf-8'))
    visual=json.loads((saved/'Visual.json').read_text(encoding='utf-8'))
    assert final['passed'] and not final.get('cleanup_error') and closed['passed'] and normal['passed'] and visual['passed']
    assert not dest.exists(),'Immutable evidence already exists'
    dest.mkdir(parents=True);files=[]
    def copy(path,relative):
        target=dest/relative;target.parent.mkdir(parents=True,exist_ok=True)
        if path.suffix in ['.json','.py','.ps1','.cs','.log']:
            value=path.read_text(encoding='utf-8-sig',errors='strict')
            value=re.sub(r'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s"\']+','<USER_HOME>',value)
            target.write_text(value,encoding='utf-8')
        else:shutil.copy2(path,target)
        files.append({'source':path.relative_to(root).as_posix(),'archive':relative,'sha256':sha(target),'bytes':target.stat().st_size})
    for path in sorted(saved.glob('*.json')):copy(path,'Reports/'+path.name)
    for path in sorted(saved.glob('*.py')):copy(path,'SavedTools/'+path.name)
    for path in sorted(saved.glob('Build*.log')):copy(path,'Builds/'+path.name)
    for folder in sorted((root/'Saved/DedicatedServer').glob('20*')):
        if not folder.is_dir():continue
        for path in sorted(folder.glob('*.json')):copy(path,'Runs/'+folder.name+'/'+path.name)
        for path in sorted(folder.glob('*.png')):copy(path,'Screenshots/'+folder.name+'/'+path.name)
    names=['dedicated_server.py','dedicated_node.py','verify_dedicated_server.py','capture_dedicated_server.py','archive_dedicated_evidence.py',
           'local_session_service.py','Start-Dedicated.ps1','Status-Dedicated.ps1','Stop-Dedicated.ps1','Build-DedicatedServer.ps1']
    for name in names:copy(root/'Scripts'/name,'Source/Scripts/'+name)
    copy(root/'Source/ProjectFGServer.Target.cs','Source/ProjectFGServer.Target.cs')
    for path in (dest/'Source').rglob('*.py'):ast.parse(path.read_text(encoding='utf-8-sig'))
    motion_path=root/'Docs/WorkLogs/Evidence/2026-12-05_MotionSync/manifest.json'
    motion=json.loads(motion_path.read_text(encoding='utf-8'))
    binaries=[dict(item,current_sha256=sha(root/item['path'])) for item in motion['binary_fingerprints']]
    assert all(item['sha256']==item['current_sha256'] for item in binaries),'Unexpected product binary change'
    content=json.loads((root/'Docs/WorkLogs/Evidence/2026-12-04_RegionalContent/manifest.json').read_text(encoding='utf-8'))
    assets=[v for v in json.loads((root/content['asset_comparison']['reference']).read_text(encoding='utf-8'))['asset_and_binary_fingerprints'] if v['path'].startswith('Content/')]
    assets+=[v for v in content['binary_and_new_material_fingerprints'] if v['path'].endswith('M_Activity.uasset')]
    assert all(sha(root/v['path'])==v['sha256'] for v in assets),'Unexpected asset change'
    summary={'passed':True,'runtime_assertions':len(final['checks']),'recorded_cases':len(final['cases']),
             'independent_region_servers':3,'independent_game_clients':2,'runtime_report':'Reports/Runtime_Final2.json',
             'cleanup':closed,'normal_launch':normal,'visual':visual,'same_product_binaries_as_motion_checkpoint':True,'unchanged_assets_compared':len(assets),
             'build_result':'ProjectFGServer target recognized; current installed engine explicitly rejects Server support',
             'unverified':['Packaged ProjectFGServer executable (no server-capable engine installed)','WAN/external PC','Production account/database/reconnection rollback','Large-population/performance soak','Human fun/naturalness acceptance']}
    (dest/'validation.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    manifest={'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),
              'archived_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),
              'state':'Uncommitted independent dedicated development launch, same existing gameplay binary; user editor untouched',
              'engine':'UE5.8.2 installed Win64 Editor executable -server/-game, server NullRHI, rendered test clients, NoSound',
              'excluded':'Config/DefaultEngine.ini, raw engine logs, server keys and transfer ticket values',
              'binary_reference':motion_path.relative_to(root).as_posix(),'binary_comparison':binaries,'files':files}
    (dest/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    assert all(sha(dest/x['archive'])==x['sha256'] for x in files)
    print(json.dumps({'passed':True,'files':len(files),'runtime_assertions':len(final['checks']),'unchanged_assets':len(assets)}))
if __name__=='__main__':main()
