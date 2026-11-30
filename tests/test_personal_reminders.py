from datetime import datetime, timedelta, timezone
import pytest
from personal_reminders import Reminders

@pytest.fixture
def fixture(tmp_path):
    now = [datetime(2026,11,28,17,tzinfo=timezone.utc)]
    store = Reminders(tmp_path, now=lambda: now[0])
    item = dict(id='muse:appointment:1', revision=1, owner='bishwas', category='confirmed',
                status='open', sensitive=False, text='Your appointment is tomorrow at noon.', source='Muse message 2026-11-28',
                first_discussed_at=(now[0]-timedelta(hours=7)).isoformat(), verified_at=now[0].isoformat(),
                due_at=(now[0]+timedelta(days=1)).isoformat(), expires_at=(now[0]+timedelta(days=2)).isoformat())
    store.ingest([item])
    store.presence({'owners':{'bishwas':True}, 'observed_at':now[0].isoformat()})
    calls=[]
    def dispatch(p):
        if p['command']=='status':
            return {'devices': {d: {'echo_connected':True} for d in ('echo-1','echo-2','echo-3')}}
        calls.append(p)
        return {'ok':True}
    return store, now, item, calls, dispatch

def offered(f):
    store, now, item, calls, dispatch = f
    assert store.tick(dispatch)['offered']
    call=calls[-1]
    assert call['device_id'] != 'echo-2'
    token=call['reminder_token']; device=call['device_id']
    assert store.offer(token,device)
    return token,device

def test_success_survives_reimport_and_restart(fixture):
    store,now,item,calls,dispatch=fixture
    token,device=offered(fixture)
    assert store.offer(token,device,answer='Yes, please!')==item['text']
    store.delivered(token)
    store.ingest([item])
    assert not Reminders(store.root,now=lambda:now[0]).tick(dispatch)['offered']

def test_no_or_wrong_device_never_reads_details(fixture):
    store,now,item,calls,dispatch=fixture
    token,device=offered(fixture)
    assert store.offer(token,'echo-2',answer='yes') is None
    assert store.offer(token,device,answer='no') is None
    assert store.offer(token,device,answer='yes') is None
    assert not store.tick(dispatch)['offered']

@pytest.mark.parametrize('kind',['away','stale','night','expired','cancelled'])
def test_rechecks_before_yes(fixture,kind):
    store,now,item,calls,dispatch=fixture
    token,device=offered(fixture)
    if kind=='away': store.presence({'owners':{},'observed_at':now[0].isoformat()})
    if kind=='stale': now[0]+=timedelta(minutes=4)
    if kind=='night': now[0]=now[0].replace(hour=2)
    if kind=='expired':
        item['expires_at']=(now[0]-timedelta(seconds=1)).isoformat(); store.ingest([item])
    if kind=='cancelled':
        item['status']='cancelled'; store.ingest([item])
    assert store.offer(token,device,answer='yes') is None

def test_sensitive_redaction_and_uncertain_playback(fixture):
    store,now,item,calls,dispatch=fixture
    item['sensitive']=True; store.ingest([item])
    token,device=offered(fixture)
    reply=store.offer(token,device,answer='yes')
    assert 'phone' in reply and item['text'] not in reply
    assert not store.tick(dispatch)['offered']
    assert store.offer(token,device,answer='yes') is None

def test_unsure_delay_and_three_attempt_limit(fixture):
    store,now,item,calls,dispatch=fixture
    item['category']='unsure'; item['due_at']=None
    item['first_discussed_at']=now[0].isoformat(); item['expires_at']=(now[0]+timedelta(days=10)).isoformat()
    store.ingest([item]); assert not store.tick(dispatch)['offered']
    now[0]+=timedelta(hours=6)
    for i in range(3):
        item['verified_at']=now[0].isoformat(); store.ingest([item])
        store.presence({'owners':{'bishwas':True},'observed_at':now[0].isoformat()})
        token,device=offered(fixture)
        assert store.offer(token,device,answer='not now') is None
        assert not store.tick(dispatch)['offered']
        now[0]+=timedelta(days=1)
    store.presence({'owners':{'bishwas':True},'observed_at':now[0].isoformat()})
    assert not store.tick(dispatch)['offered']

def test_invalid_batch_is_atomic(fixture):
    store,now,item,calls,dispatch=fixture
    bad=dict(item,id='bad',owner='unknown')
    with pytest.raises(ValueError): store.ingest([dict(item,id='new'),bad])
    assert store.status()['items']==1

def test_missing_presence_and_stale_collection(fixture):
    store,now,item,calls,dispatch=fixture
    now[0]+=timedelta(minutes=4)
    assert not store.tick(dispatch)['offered']
    store.presence({'owners':{'bishwas':True},'observed_at':now[0].isoformat()})
    item['verified_at']=(now[0]-timedelta(hours=37)).isoformat(); store.ingest([item])
    assert not store.tick(dispatch)['offered']

def test_update_cancels_pending_and_never_resurrects(fixture):
    store,now,item,calls,dispatch=fixture
    token,device=offered(fixture)
    item['revision']=2; store.ingest([item])
    assert store.offer(token,device,answer='yes') is None
    item['status']='done'; store.ingest([item]); item['status']='open'
    with pytest.raises(ValueError): store.ingest([item])

def test_single_pending_across_speakers(fixture):
    store,now,item,calls,dispatch=fixture
    store.ingest([dict(item,id='second')])
    assert store.tick(dispatch)['offered']
    assert not store.tick(dispatch)['offered']
    assert len(calls)==1

@pytest.mark.parametrize('answer,expected', [('yes',2),('no',1)])
def test_voice_consent_bypasses_backend(fixture, monkeypatch, tmp_path, answer, expected):
    from types import SimpleNamespace
    import hassmic_jarvis as bridge
    store,now,item,calls,dispatch=fixture
    assert store.tick(dispatch)['offered']
    payload=calls[-1]
    monkeypatch.setattr('personal_reminders.service',lambda:store)
    monkeypatch.setattr('device_context.device_id',lambda:payload['device_id'])
    monkeypatch.setattr('conversation_loop.stand_down_remaining',lambda:0)
    events=iter([('info',{'satellite':{'supports_jarvis_followup':True}},b''),('run-pipeline',{'start_stage':'asr'},b'')])
    wire=SimpleNamespace(sock=SimpleNamespace(settimeout=lambda _:None),send=lambda *a:None,
                         next_event=lambda:next(events),ready=lambda _:False)
    announcements=bridge.Announcements(); announcements.handle(payload)
    spoken=[]
    monkeypatch.setattr(bridge,'capture',lambda *a,**kw:True)
    monkeypatch.setattr(bridge,'play',lambda *a,**kw:None)
    def synthesize(text,path): spoken.append(text); return path
    def backend(_): raise AssertionError('Reminder consent must not contact Pasture')
    bridge.serve(wire,lambda _:answer,backend,synthesize,tmp_path,announcements=announcements,max_turns=1)
    assert len(spoken)==expected
    if answer=='yes': assert spoken[-1]==item['text']

def test_quiet_hours_rechecked_after_synthesis(fixture):
    store,now,item,calls,dispatch=fixture
    now[0]=now[0].replace(hour=1,minute=59,second=59)+timedelta(days=1) # 20:59:59 Eastern
    item['verified_at']=now[0].isoformat();store.ingest([item])
    store.presence({'owners':{'bishwas':True},'observed_at':now[0].isoformat()})
    token,device=offered(fixture)
    assert store.valid_playback(token,device,'offered')
    assert store.offer(token,device,answer='yes')
    now[0]+=timedelta(seconds=2)
    assert not store.valid_playback(token,device,'speaking')

def test_direct_reserves_once_and_reads_content_during_testing(fixture):
    store,now,item,calls,dispatch=fixture
    item['sensitive']=True
    store.ingest([item])
    store.tick(dispatch)
    call=calls[-1]; token=call['reminder_token']; device=call['device_id']
    assert store.reserve_direct(token,'echo-2') is None
    intro,body=store.reserve_direct(token,device)
    assert 'Bishwas' in intro and body==item['text']
    assert store.reserve_direct(token,device) is None
    assert store.valid_playback(token,device,'speaking')
    store.delivered(token)
    store.ingest([item])
    assert not store.tick(dispatch)['offered']


def test_direct_rechecks_presence(fixture):
    store,now,item,calls,dispatch=fixture
    store.tick(dispatch); call=calls[-1]
    store.presence({'owners':{},'observed_at':now[0].isoformat()})
    assert store.reserve_direct(call['reminder_token'],call['device_id']) is None


def test_direct_audio_pause_and_reply_window(fixture,tmp_path):
    import wave
    from reminder_audio import deliver
    store,now,item,calls,dispatch=fixture
    store.tick(dispatch);call=calls[-1]; played=[];spoken=[]
    def synth(text,path):
        spoken.append(text)
        with wave.open(path,'wb') as f:
            f.setparams((1,2,8000,0,'NONE','not compressed'))
            f.writeframes(b'\x01\x01'*800)
        return path
    def play(wire,path,**kwargs):
        assert kwargs=={'followup':True}
        with wave.open(path,'rb') as f: data=f.readframes(f.getnframes())
        gap_start=(6000+4800+800)*2
        assert data[gap_start:gap_start+48000]==bytes(48000)
        played.append(path)
    deliver(store,call['reminder_token'],call['device_id'],tmp_path,synth,play,None)
    assert len(played)==1 and spoken[0]==item['text']
    assert not store.tick(dispatch)['offered']

@pytest.mark.parametrize('phrase,count',[('Okay, give me five more reminders',5),('read me 3 reminders',3),('next reminder',1)])
def test_more_request_parsing(phrase,count):
    from reminder_replies import interpret
    assert interpret(phrase)==('more',count)


def test_requested_batch_and_receipts_survive_recollection(fixture,tmp_path):
    import wave
    from reminder_replies import respond
    store,now,item,calls,dispatch=fixture
    store.tick(dispatch);call=calls[-1];token=call['reminder_token'];device=call['device_id']
    store.reserve_direct(token,device);store.delivered(token)
    assert store.record_reply(token,device,'got it',1)
    additions=[dict(item,id='extra:'+str(n),text='Reminder '+str(n)) for n in range(5)]
    store.ingest(additions)
    spoken=[];played=[]
    def synth(text,path):
        spoken.append(text)
        with wave.open(path,'wb') as f:
            f.setparams((1,2,8000,0,'NONE','not compressed'));f.writeframes(bytes(1600))
        return path
    def play(wire,path,**kw):played.append(kw)
    assert respond(store,token,device,'give me five more reminders',tmp_path,synth,play,None)
    assert len(spoken)==5 and all(p=={'followup':False} for p in played)
    store.ingest(additions)
    assert store.next_requested(token,device) is None
    with store.db() as db:
        assert db.execute('SELECT count(*) FROM reminder_receipts').fetchone()[0]==6
        assert db.execute('SELECT heard FROM reminder_receipts WHERE token=?',(token,)).fetchone()[0]==1
    assert not store.tick(dispatch)['offered']


def test_requested_batch_cannot_cross_owner_or_device(fixture):
    store,now,item,calls,dispatch=fixture
    store.tick(dispatch);call=calls[-1];token=call['reminder_token'];device=call['device_id']
    store.reserve_direct(token,device);store.delivered(token)
    store.ingest([dict(item,id='tika:1',owner='tika')])
    store.presence({'owners':{'bishwas':True,'tika':True},'observed_at':now[0].isoformat()})
    assert store.next_requested(token,device) is None
    assert store.next_requested(token,'echo-2') is None
    assert not store.record_reply(token,'echo-2','got it',1)

@pytest.mark.parametrize('phrase,heard',[
 ('Yeah, got it. Thank you.',True),('Thanks for the reminder',True),
 ('Okay, thanks, I heard that',True),('I did not hear the reminder',False),
 ('Thanks but I missed it',False)])
def test_natural_acknowledgments(phrase,heard):
    from reminder_replies import interpret
    assert interpret(phrase)==('heard',heard)


@pytest.mark.parametrize('device',['echo-1','echo-3'])
def test_targeted_schedule_keeps_requested_room(fixture,device):
    store,now,item,calls,dispatch=fixture
    assert store.tick(dispatch,device=device)['device_id']==device


def test_targeted_schedule_no_doorway_or_fallback(fixture):
    store,now,item,calls,dispatch=fixture
    assert not store.tick(dispatch,device='echo-2')['ok']
    def offline(p):return {'devices':{'echo-1':{'echo_connected':True}}}
    assert store.tick(offline,device='echo-3')['reason']=='no_allowed_speaker'
    assert not calls


def test_midday_schedule():
    from scripts.activate_reminder_cron import schedule_lines
    lines=schedule_lines()
    assert len(lines)==4
    assert all('*/30' not in line for line in lines)
    assert '0 8,10-14,16,18,20 * * 1-5' in lines[0]
    assert '30 10-13 * * 1-5' in lines[1]
    assert all('tick echo-3' in line for line in lines[:2])
    assert all('tick echo-3' in line for line in lines[2:])


def test_presence_refresh_failure_prevents_cached_home_delivery(fixture):
    store,now,item,calls,dispatch=fixture
    store.refresh_presence=lambda _:False
    assert store.tick(dispatch)['reason']=='presence_refresh_failed'
    assert not calls


def test_presence_refresh_replaces_cached_home_before_selection(fixture):
    store,now,item,calls,dispatch=fixture
    def refresh(s):
        s.presence({'owners':{'bishwas':False},'observed_at':now[0].isoformat(),'request_id':'request-1'})
        return True
    store.refresh_presence=refresh
    assert not store.tick(dispatch)['offered']
    with store.db() as db:assert db.execute('SELECT request_id FROM presence_refresh').fetchone()[0]=='request-1'

@pytest.mark.parametrize('presence_state', ['missing', 'away', 'stale'])
def test_timing_only_reminders_do_not_require_presence(fixture, presence_state):
    store, now, item, calls, dispatch = fixture
    store.require_presence = False
    def unexpected_refresh(_):
        pytest.fail('Timing-only reminders must not contact Home Assistant')
    store.refresh_presence = unexpected_refresh
    if presence_state == 'missing':
        with store.db() as db:
            db.execute('DELETE FROM presence')
    elif presence_state == 'away':
        store.presence({'owners': {}, 'observed_at': now[0].isoformat()})
    else:
        now[0] += timedelta(minutes=4)
    token, device = offered(fixture)
    assert store.offer(token, device, answer='yes') == item['text']
    store.delivered(token)
    assert not store.tick(dispatch)['offered']


def test_timing_only_still_respects_quiet_hours(fixture):
    store, now, item, calls, dispatch = fixture
    store.require_presence = False
    now[0] = now[0].replace(hour=3)
    assert not store.tick(dispatch)['offered']
    assert not calls


@pytest.mark.parametrize('ha,override,expected', [('', None, False), ('http://ha.test', None, True),
    ('http://ha.test', 'false', False), ('', 'true', True)])
def test_presence_configuration_in_fresh_process(tmp_path, ha, override, expected):
    import os, subprocess, sys
    env = dict(os.environ, JARVIS_REMINDER_HA_URL=ha, JARVIS_REMINDER_DIR=str(tmp_path))
    env.pop('JARVIS_REMINDER_REQUIRE_PRESENCE', None)
    if override is not None:
        env['JARVIS_REMINDER_REQUIRE_PRESENCE'] = override
    output = subprocess.check_output([sys.executable, '-c',
        'from personal_reminders import service; print(service().require_presence)'], env=env, text=True)
    assert output.strip() == str(expected)
