"""Offline saved-lattice placement checks, including a single inner-ring gate."""
import json
import math
from pathlib import Path
import boss_layout
import raid_geography
import world_layout as w
from traversal_geometry import geometry,STEP


def verify():
    report={'passed':None,'raids':[],'bosses':[],'checks':[],'method':'Authored configuration and shared saved-terrain lattice; physical nav/walking checked separately'}
    for r,data in enumerate(raid_geography.DEFINITIONS):
        g=geometry(r);cx,cy,_=data['position'];samples=[]
        for i in range(720):
            a=math.tau*i/720;x=cx+math.cos(a)*9250;y=cy+math.sin(a)*9250
            ix=int((x-g['ox'])/STEP);iy=int((y-g['oy'])/STEP)
            gx=(x-g['ox'])/STEP+.5;gy=(y-g['oy'])/STEP+.5;ix=int(gx);iy=int(gy);tx=gx-ix;ty=gy-iy;stride=g['nx']+2
            field=g['signed'];value=(field[iy*stride+ix]*(1-tx)+field[iy*stride+ix+1]*tx)*(1-ty)+(field[(iy+1)*stride+ix]*(1-tx)+field[(iy+1)*stride+ix+1]*tx)*ty
            samples.append(value>=0)
        groups=sum(value and not samples[i-1] for i,value in enumerate(samples))
        if all(samples):groups=1
        inside=all(w.contains(w.REGIONS[r]['boundary'],cx+math.cos(i*math.tau/48)*8000,cy+math.sin(i*math.tau/48)*8000) for i in range(48))
        report['checks'].append({'passed':groups==1 and not all(samples) and inside,'message':'Exactly one traversable angular group crosses the closed inner ring; arena floor fits actual region','region':r})
        report['raids'].append({'region':r,'center':data['position'],'entry':data['entry'],'connector_zones':data['connector_zones'],'ring_radius_cm':9250,'ring_sample_count':720,'open_samples':sum(samples),'gate_groups':groups,'floor_inside_region':inside,'placement':data['placement_intent']})
    for site in boss_layout.bosses():
        r=site['region'];x,y=site['position'][:2];border=boss_layout.perimeter_gap(r,x,y);road=boss_layout.road_gap(r,x,y)
        report['bosses'].append({'zone':site['zone'],'position':site['position'],'perimeter_gap_cm':border,'road_gap_cm':road})
        report['checks'].append({'passed':border>=20000 and road>=7000 and not raid_geography.owns(r,x,y),'message':'Ordinary boss is inland, off the travel lane and outside the dedicated raid zone','zone':site['zone']})
    report['passed']=all(c['passed'] for c in report['checks']);return report


if __name__=='__main__':
    report=verify();target=Path(__file__).resolve().parent.parent/'Saved/Codex/FieldPlacement/GeographyVerification.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'gates':[(r['region'],r['gate_groups'],r['open_samples']) for r in report['raids']]}))
