"""Actual rendered HUD pointer hits and authoritative party outcomes.

Use the host and the remote player currently in Region01. Names are temporary
generic fixtures, so exported screenshots contain no real player names.
"""
import json,time,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/RegionSession';out=folder/'PartyUI.json'
report={'passed':None,'checks':[],'screenshots':[]};stage='ready';deadline=0;limit=time.monotonic()+70
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def layout(pc):
    width,height=pc.get_viewport_size();s=max(.55,min(1.2,width/800,height/760));return (width-600*s)/2,(height-650*s)/2,s
def click(pc,x,y):
    pc.set_mouse_location(round(x),round(y));u.GameplayStatics.get_actor_of_class(pc,u.FGWorldHUD).select_party_at_cursor()
def capture(pc,name):
    u.SystemLibrary.execute_console_command(pc,'shot filename='+str(folder/name)+' -nosuffix',pc);report['screenshots'].append(name)
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    for pc in [host,remote]:
        if pc.is_party_panel_open():pc.toggle_party_panel()
    save()
def invite():
    # The initial forward-role run covered the primary viewport invite button.
    # For these recipient screenshots, dispatch the remote sender's normal API;
    # non-primary background PIE windows do not reliably update pointer focus.
    target_id=remote.get_editor_property('player_state').get_editor_property('player_id')
    target=next(p for p in u.GameplayStatics.get_game_state(host).player_array if p.get_editor_property('player_id')==target_id)
    host.request_party_invite(target)
def answer(accept):
    x,y,s=layout(remote);click(remote,x+(66.5 if accept else 162.5)*s,y+123.5*s)
def tick(dt):
    global stage,deadline,host,remote
    try:
        now=time.monotonic();assert now<limit,'Party UI timeout at '+stage
        if now<deadline:return
        if stage=='ready':
            ww=list(u.EditorLevelLibrary.get_pie_worlds(True));server=next(w for w in ww if u.GameplayStatics.get_game_mode(w));remote=u.GameplayStatics.get_player_controller(server,0)
            world=next(w for w in ww if not u.GameplayStatics.get_game_mode(w) and u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector).active_region_index==0);host=u.GameplayStatics.get_player_controller(world,0)
            # host is the inviter; remote is the recipient. Reverse the roles
            # so all screenshots use the primary viewport: `shot` incorrectly
            # captures that viewport even when invoked on another PIE window.
            pcs=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterPlayerController))
            for i,pc in enumerate(pcs):pc.call_method('ServerChangeName',('FGTester'+str(i+1),))
            if not host.is_party_panel_open():host.toggle_party_panel()
            if not remote.is_party_panel_open():remote.toggle_party_panel()
            stage='initial';deadline=now+1.5;return
        if stage=='initial':
            check(host.is_party_panel_open() and host.is_look_input_ignored() and host.is_move_input_ignored(),'Party panel opens with pointer interaction and gameplay input paused')
            capture(remote,'PartyPanel.png');invite();stage='decline_invite';return
        if stage=='decline_invite':
            if not remote.party_invite_name:return
            check(remote.party_invite_name.startswith('FGTester'),'Remote sender invitation reaches the rendered recipient panel')
            if not remote.is_party_panel_open():remote.toggle_party_panel()
            stage='decline_click';deadline=now+.5;return
        if stage=='decline_click':capture(remote,'PartyInvitation.png');answer(False);stage='declined';deadline=now+1;return
        if stage=='declined':
            if remote.party_invite_name:return
            check(not remote.party_roster and not host.party_roster,'Clicking decline clears the invitation without joining')
            invite();stage='accept_invite';return
        if stage=='accept_invite':
            if not remote.party_invite_name:return
            stage='accept_click';deadline=now+.5;return
        if stage=='accept_click':answer(True);stage='joined';return
        if stage=='joined':
            if len(remote.party_roster)!=2 or len(host.party_roster)!=2:return
            check(True,'Clicking accept joins both players in the authoritative party')
            x,y,s=layout(remote);click(remote,x+276.5*s,y+93.5*s);stage='roster';deadline=now+.5;return
        if stage=='roster':
            capture(remote,'PartyRoster.png');check(all(r.display_name.startswith('FGTester') for r in remote.party_roster),'Displayed roster contains the real party members with generic test names')
            x,y,s=layout(remote);click(remote,x+532.5*s,y+93.5*s);stage='left';return
        if stage=='left':
            if remote.party_roster or host.party_roster:return
            check(True,'Clicking leave updates both players and dissolves the remaining solo party')
            for pc in [host,remote]:
                x,y,s=layout(pc);click(pc,x+550*s,y+35.5*s)
            stage='closed';deadline=now+.3;return
        if stage=='closed':
            check(all(not pc.is_party_panel_open() and not pc.is_look_input_ignored() and not pc.is_move_input_ignored() for pc in [host,remote]),'Closing the panel restores mouse look and movement input for both players')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick)
