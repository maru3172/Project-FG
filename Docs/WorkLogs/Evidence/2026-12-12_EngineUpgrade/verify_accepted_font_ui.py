"""Render the final HUD/map with one client, keeping the three real servers."""
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

project = Path(__file__).resolve().parents[4]
evidence = Path(__file__).resolve().parent
launch = json.loads(subprocess.check_output([sys.executable, '-B', '-X', 'utf8',
    'Scripts/dedicated_server.py', 'start', '--clients', '1', '--verify-hooks', '--render-clients'],
    cwd=project, text=True, encoding='utf-8'))
deadline = time.monotonic() + 180
while time.monotonic() < deadline:
    active = json.loads((project/'Saved/DedicatedServer/Active.json').read_text(encoding='utf-8-sig'))
    if active.get('manager_pid') == launch['manager_pid']:
        assert active.get('state') != 'failed', active.get('error')
        if active.get('state') == 'ready':break
    time.sleep(.2)
else:raise TimeoutError('Single rendered client cluster readiness')
helper = project/'Scripts/verify_dedicated_server.py'
code = helper.read_text(encoding='utf-8-sig')
assert code.count('save()\ntry:') == 1
sys.argv = [str(helper), 'AcceptedFontUI.json']
__file__ = str(helper)
exec(compile(code.split('save()\ntry:',1)[0],str(helper),'exec'),globals())
report['fixture'] = 'Three dedicated servers and one rendered remote client, 1280x720; final font source; no subjective art/fun approval'
report['launch'] = launch
report['images'] = []
save()
try:
    wait(lambda: owner() and owner()['inventory']==3,150)
    cmd('region1','prepare')
    press('SelectFirstWeapon')
    wait(lambda: owner() and owner()['slot']==0 and not owner()['motion']['bSwitching'])
    ammo=owner()['clip']
    press('DoStartFiring');time.sleep(.2);press('DoStopFiring')
    wait(lambda: owner() and owner()['clip']<ammo)
    check(True,'Actual rendered client fires and its authoritative ammunition decreases')
    time.sleep(.7)
    cmd('client1','screenshot',label='acceptedfont_field')
    report['images'].append(str(folder/'client1_acceptedfont_field.png'))
    for index in range(3):
        cmd('client1','map',region=index);time.sleep(.8)
        label='acceptedfont_map'+str(index+1)
        cmd('client1','screenshot',label=label)
        report['images'].append(str(folder/('client1_'+label+'.png')))
    wait(lambda: all(Path(p).exists() and Path(p).stat().st_size>10000 for p in report['images']))
    sys.path.insert(0,str(project/'Scripts'))
    from terrain_map_image import read_png
    report['glyph_pixel_checks']=[]
    for image_path in report['images']:
        width,height,channels,rows=read_png(Path(image_path))
        assert (width,height)==(1280,720)
        box=(130,640,243,715) if 'field' in image_path else (16,10,600,105)
        left,top,right,bottom=box
        bright=sum(min(rows[y][x*channels:x*channels+3])>210 for y in range(top,bottom) for x in range(left,right))
        report['glyph_pixel_checks'].append({'image':image_path,'box':box,'bright_glyph_pixels':bright,'minimum':100})
        check(bright>=100,'Visible text pixels exist in the ammo/title region: '+Path(image_path).name)
    check(True,'All three regional maps and the first-person HUD produce actual 1280x720 captures')
    report['manual_review']='Pending direct image inspection'
    report['passed']=True
except Exception:
    report.update(passed=False,error=traceback.format_exc())
finally:
    save()
    subprocess.run([sys.executable,'-B','-X','utf8','Scripts/dedicated_server.py','stop'],cwd=project,check=True)
    closed=folder/'EnvironmentClosed.json';deadline=time.monotonic()+40
    while time.monotonic()<deadline and not closed.exists():time.sleep(.2)
    report['cleanup']=json.loads(closed.read_text()) if closed.exists() else {'passed':False}
    if not report['cleanup']['passed']:report['passed']=False
    save()
    (evidence/'AcceptedFontUIRun.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'checks':len(report['checks']),'error':report.get('error'),'images':report['images']}))
