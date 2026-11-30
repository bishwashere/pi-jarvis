"""Offline reconstruction checks; no apps, Pi, HA or audio are contacted."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from scripts.render_reminder_setup import ROOT, render_setup
from scripts.check_public_files import blocked_path


def settings():
    return dict(collector_repo='/tmp/new collector', pi_repo='/home/test/new jarvis',
                ha_url='http://ha.test:8123', pi_command_url='http://pi.test:8765/command',
                phone_entities={'bishwas':'person.first', 'tika':'person.second'},
                scheduled_device='echo-3', allowed_devices=['echo-1','echo-3'],
                codex_chat_id='test-codex', codex_host_id='local',
                muse_chat_id='test-muse', collector_thread_id='test-coordinator')


def test_fresh_bundle(tmp_path):
    out=render_setup(settings(),tmp_path/'bundle','test-token-'*4,'2026-11-29')
    for path in out.glob('*.txt'):
        assert not re.search(r'\{\{[A-Z_]+\}\}',path.read_text())
    for name in ('codex-question','muse-question'):
        text=(out/(name+'.txt')).read_text()
        assert 'credit card' in text and '2026-11-29' in text
    cron=(out/'pi-crontab.txt').read_text().splitlines()
    assert len(cron)==4
    assert all("'/home/test/new jarvis/scripts/reminder-client' tick echo-3" in line for line in cron)
    assert [line.split()[:5] for line in cron]==[
        ['0','8,10-14,16,18,20','*','*','1-5'],['30','10-13','*','*','1-5'],
        ['0','8,10-14,16,18,20','*','*','0,6'],['30','10-13','*','*','0,6']]
    ha=(out/'ha-automation.yaml').read_text()
    assert 'trigger: webhook' in ha and 'time_pattern' not in ha
    assert 'request_id' in ha and 'local_only: true' in ha
    rest=(out/'ha-rest-command.yaml').read_text()
    assert 'person.first' in rest and 'person.second' in rest
    assert 'http://pi.test:8765/command' in rest
    assert json.loads((out/'automation-settings.json').read_text())['rrule']=='FREQ=DAILY;BYHOUR=8,18;BYMINUTE=0;BYSECOND=0'
    assert out.stat().st_mode & 0o777 == 0o700
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in out.iterdir())


def test_renderer_from_relocated_checkout(tmp_path):
    clone=tmp_path/'clone'
    for rel in ('scripts/render_reminder_setup.py','scripts/activate_reminder_cron.py',
                'collection/defaults.json','collection/excluded-topics.json',
                'home_assistant/personal_reminder_presence.yaml'):
        target=clone/rel;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/rel,target)
    shutil.copytree(ROOT/'docs/personal-reminders/prompts',clone/'docs/personal-reminders/prompts')
    config=tmp_path/'config.json';config.write_text(json.dumps(settings()))
    import os,sys
    subprocess.run([sys.executable,str(clone/'scripts/render_reminder_setup.py'),
                    '--config',str(config),'--output',str(tmp_path/'output')],
                   cwd=tmp_path,env={**os.environ,'JARVIS_COMMAND_SERVER_TOKEN':'test-token-'*4},
                   check=True,capture_output=True)
    assert (tmp_path/'output/codex-scheduler.txt').is_file()


@pytest.mark.parametrize('key,value', [('pi_repo','relative'),('codex_chat_id','REPLACE_WITH_ID'),
    ('ha_url','http://user:password@ha.test'),('scheduled_device','echo-2')])
def test_invalid_settings_rejected(tmp_path,key,value):
    config=settings();config[key]=value
    with pytest.raises(ValueError):render_setup(config,tmp_path/'out','test-token-'*4)
    assert not (tmp_path/'out').exists()


@pytest.mark.parametrize('name',['collection/current.json','collection/runs/test.json',
    'collection/installation.local.json','collection/dedicated-chats.json',
    'collection/generated/ha-secrets.yaml','collection/pending-test.txt','backups/cron'])
def test_local_artifacts_excluded(name):
    assert blocked_path(name)


@pytest.mark.parametrize('name',['collection/defaults.json','collection/excluded-topics.json',
    'collection/installation.example.json','docs/personal-reminders/prompts/codex-scheduler.txt'])
def test_reconstruction_inputs_included(name):
    assert not blocked_path(name)


def test_timing_only_bundle_needs_no_home_assistant(tmp_path):
    config = settings()
    out = render_setup(config, tmp_path/'bundle', 'test-token-'*4)
    assert (out/'ha-automation.yaml').exists()
    del config['ha_url']
    del config['phone_entities']
    render_setup(config, out, 'test-token-'*4)
    assert not list(out.glob('ha-*.yaml'))
    env = (out/'pi-reminders.env').read_text()
    assert 'JARVIS_REMINDER_REQUIRE_PRESENCE=false' in env
    assert "JARVIS_REMINDER_HA_URL=''" in env
    assert (out/'pi-crontab.txt').read_text()
