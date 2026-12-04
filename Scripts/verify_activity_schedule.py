"""Accelerated real authority clock transitions and replicated random selection.
Time fields are fixtures; this is not a real 20-minute endurance observation.
"""
import json,time,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/RegionalContent'
server=next(w for w in u.EditorLevelLibrary.get_pie_worlds(True) if u.GameplayStatics.get_game_mode(w))
worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);region=d.active_region_index
output=folder/globals().get('output_name',f'ScheduleRegion{region+1}.json')
report={'passed':None,'checks':[],'regional_zones':[],'public_zones':[],'random_kinds':[],
        'fixture':'Actual Director tick with advanced time fields, 8 regional windows and 12 public draws; actual replicated client arrays; no 20-minute/long-duration claim'}
stage='future';index=0;deadline=0;limit=time.monotonic()+100
zones=[i for i,z in enumerate(d.zones) if z.region_index==region and not z.get_editor_property('bDedicatedRaidZone')]
sites=[a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity) if a.phase_index==0 and not a.get_editor_property('bPublic')]
pool=list(d.get_editor_property('PublicActivityPool'));old_pc=u.GameplayStatics.get_player_controller(server,0)
def save():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def set_event(seq,public,start,end,zone=None,selected=False):
    ev=u.FGPublicEvent();ev.set_editor_property('region_index',region);ev.set_editor_property('zone_index',d.get_rotation_zone(region,seq) if zone is None else zone)
    ev.set_editor_property('sequence',seq);ev.set_editor_property('start_time',start);ev.set_editor_property('end_time',end);ev.set_editor_property('bActivitySelected',selected)
    d.set_editor_property('PublicEvents' if public else 'RegionalActivities',[ev])
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    if old_pc.is_world_map_open():old_pc.toggle_world_map()
    save()
def tick(dt):
    global stage,index,deadline,chosen
    try:
        now=time.monotonic();clock=d.get_world_time();assert now<limit,'Schedule runtime timeout'
        if now<deadline:return
        if stage=='future':
            set_event(index,False,clock+3,clock+183);d.set_editor_property('PublicEvents',[]);stage='before';deadline=now+.45;return
        if stage=='before':
            check(not any(a.is_available() for a in sites),'No regional site is available before its scheduled window')
            set_event(index,False,clock-.1,clock+180);stage='active';deadline=now+.45;return
        if stage=='active':
            active=[a for a in sites if a.is_available()];zone=zones[index%4]
            check(len(active)==1 and active[0].zone_index==zone,'Exactly the scheduled ordinary zone exposes the regional activity')
            check(active[0].kind==[u.FGActivityKind.RECOVERY,u.FGActivityKind.RELAY,u.FGActivityKind.GROWTH][region],'Regional gameplay remains fixed across every zone window')
            report['regional_zones'].append(zone)
            set_event(index,False,clock-180.01,clock-.01);stage='advance';deadline=now+.45;return
        if stage=='advance':
            ev=d.get_editor_property('RegionalActivities')[0]
            check(ev.sequence==index+1 and ev.zone_index==zones[(index+1)%4] and ev.start_time>d.get_world_time(),'Actual clock expiry schedules the next ordinary zone after the interval')
            index+=1
            if index==8:
                check(all(len(set(report['regional_zones'][i:i+4]))==4 for i in [0,4]) and report['regional_zones'][:4]==report['regional_zones'][4:],'Two real rotations visit all four zones before returning and exclude raid zones')
                index=0;stage='random';return
            stage='future';return
        if stage=='random':
            set_event(index,True,clock-.1,clock+120,zone=-1,selected=False);stage='picked';deadline=now+.5;return
        if stage=='picked':
            ev=d.public_events[0]
            check(ev.get_editor_property('bActivitySelected') and ev.get_editor_property('ActivityKind') in pool,'Authority chooses a public activity from the configured random pool')
            check(ev.zone_index==zones[index%4],'Public activity kind randomization preserves no-repeat zone rotation')
            chosen=ev.get_editor_property('ActivityKind');report['random_kinds'].append(str(chosen));report['public_zones'].append(ev.zone_index)
            stage='replication';deadline=now+.4;return
        if stage=='replication':
            for w in worlds:
                cd=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);events=list(cd.public_events)
                if len(events)!=1 or events[0].sequence!=index or events[0].get_editor_property('ActivityKind')!=chosen:
                    deadline=now+.15;return
            check(True,'Every actual client receives the same authority-selected kind and sequence')
            index+=1
            if index<12:stage='random';return
            check(all(len(set(report['public_zones'][i:i+4]))==4 for i in [0,4,8]),'Three public rotations never return before every ordinary zone has run')
            report['observed_random_kind_count']=len(set(report['random_kinds']))
            report['random_draw_note']='Observed sample only; no proof of uniform long-run frequency or subjective variety.'
            old_pc.toggle_world_map();old_pc.select_map_region(0);old_pc.browse_next_region()
            check(old_pc.get_map_region()==1,'The E handler still browses regions while the world map is open')
            old_pc.show_current_region();old_pc.toggle_world_map();finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick);u._fg_regional_check={'finish':finish,'output':str(output)}
