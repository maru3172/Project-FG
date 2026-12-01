"""Offline integrity and saved-report validation; does not play the game."""
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[4]
checks=[]


def check(ok,name):
    assert ok,name
    checks.append(name)


def read(name):return json.loads((ROOT/name).read_text(encoding='utf-8-sig'))


manifest=read('manifest.json')
for item in manifest['files']:
    raw=(ROOT/item['archive']).read_bytes()
    check(len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'],'Archive hash: '+item['archive'])
for item in manifest['implementation_files']:
    check(hashlib.sha256((PROJECT/item['path']).read_bytes()).hexdigest()==item['sha256'],'Implementation hash: '+item['path'])
for path in ROOT.glob('*.json'):
    if path.name!='validation.json':json.loads(path.read_text(encoding='utf-8-sig'))
    checks.append('JSON parsed: '+path.name)
for name in ['ZoneBossVerification.json','WorldPatrolVerification.json','RegionalTravelVerification.json','RegionalMapViewVerification.json','FinalRegionAssetInspection.json','RegionalTraversalRelief.json','FinalMapTextureInspection.json']:
    d=read(name)
    check(d.get('passed') is True and not d.get('error') and not d.get('cleanup_error'),'Saved successful report: '+name)
boss=read('ZoneBossVerification.json')
check({z['zone'] for z in boss['zones']}==set(range(12)),'All twelve boss encounters were exercised')
view=read('RegionalMapViewVerification.json')
for r in view['regions']:
    check(r['zoom']==1 and r['minimum_zoom']==1 and r['configured_map_width_pixels']==r['viewport'][0]
          and r['configured_map_height_pixels']==r['viewport'][1],'Complete initial regional map, no crop: '+str(r['region']))
inspection=read('FinalMapTextureInspection.json')
for texture in inspection['textures']:
    check(texture['width']==4096 and texture['height']==4096 and 'TraversalRelief' in texture['name'],'Final 4K texture: '+texture['name'])
for i in range(1,4):
    p=PROJECT/f'SourceArt/World/T_Region_{i}_TraversalRelief.png';raw=p.read_bytes()
    check(struct.unpack_from('>II',raw,16)==(4096,4096),'4K source PNG: '+str(i))
    check(not (PROJECT/f'Content/World/Prototype/Maps/T_Region_{i}_TerrainCapture.uasset').exists(),'Unused satellite prototype removed: '+str(i))
for item in manifest['implementation_files']:
    if item['path'].endswith('.py'):
        p=PROJECT/item['path'];compile(p.read_text(encoding='utf-8-sig'),str(p),'exec');checks.append('Python syntax: '+item['path'])
log=PROJECT/'Docs/WorkLogs/2026-11-30_구역보스_실제지형지도.md'
for path in [log,PROJECT/'Docs/WorkLogs/README.md']:
    for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
        if re.match(r'\w+://',link) or link.startswith('#'):continue
        check((path.parent/link.split('#')[0]).resolve().exists(),'Markdown link: '+link)
check('Result: Succeeded' in (ROOT/'CompleteRegionalMapBuild.log').read_text(encoding='utf-8-sig'),'Final regional-map native build succeeded')
check(b'SecurityToken=' not in (PROJECT/'Config/DefaultEngine.ini').read_bytes(),'Generated device token excluded from tracked config')
result={'passed':True,'scope':'Offline archive/source/links and saved reports; runtime reports come from different documented native build stages',
        'checks':checks,'count':len(checks)}
(ROOT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
metrics={'boss_report_checks':len(boss['checks']),'boss_zones':len(boss['zones']),
         'ordinary_report_checks':len(read('WorldPatrolVerification.json')['checks']),
         'travel_report_checks':len(read('RegionalTravelVerification.json')['checks']),
         'map_view_report_checks':len(view['checks']),'map_view_regions':view['regions'],
         'relief':read('RegionalTraversalRelief.json')['regions'],
         'source_png_total_bytes':sum((PROJECT/f'SourceArt/World/T_Region_{i}_TraversalRelief.png').stat().st_size for i in range(1,4)),
         'texture_asset_total_bytes':sum((PROJECT/f'Content/World/Prototype/Maps/T_Region_{i}_TraversalRelief.uasset').stat().st_size for i in range(1,4)),
         'limits':'Counts are assertions/content or configured render extents, not quality percentages; no frame/VRAM/player-fun benchmark'}
(ROOT/'metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'passed':True,'checks':len(checks)}))
