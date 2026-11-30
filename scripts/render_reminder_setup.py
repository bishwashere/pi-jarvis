"""Render an offline setup bundle. Does not contact apps, change cron, or speak."""
import sys
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PROMPTS = ROOT / 'docs/personal-reminders/prompts'


def render_setup(config, output, token, date='[today in America/New_York]'):
    required = ('collector_repo','pi_repo','pi_command_url',
                'scheduled_device','allowed_devices','codex_chat_id','codex_host_id',
                'muse_chat_id','collector_thread_id')
    if any(k not in config for k in required):
        raise ValueError('Installation settings are incomplete')
    if any(v in json.dumps(config) for v in ('REPLACE_WITH_', '/ABSOLUTE/', 'HOME_ASSISTANT_HOST', 'PI_HOST')):
        raise ValueError('Replace example installation placeholders first')
    for key in ('collector_repo','pi_repo'):
        if not Path(config[key]).is_absolute() or any(c in config[key] for c in '\n\r%'):
            raise ValueError('Repository paths must be absolute without newline or percent characters')
    use_presence = bool(config.get('ha_url', '').strip())
    for key in (('ha_url','pi_command_url') if use_presence else ('pi_command_url',)):
        u=urlsplit(config[key])
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.query or u.fragment:
            raise ValueError('Use plain HTTP(S) LAN URLs without credentials, query or fragment')
    if not token or len(token)<24 or any(c in token for c in '\n\r'):
        raise ValueError('Set a unique JARVIS_COMMAND_SERVER_TOKEN of at least 24 characters')
    if config['scheduled_device'] not in config['allowed_devices']:
        raise ValueError('Scheduled speaker must be an allowed speaker')
    if use_presence:
        if set(config.get('phone_entities', {})) != {'bishwas','tika'}:
            raise ValueError('This profile requires bishwas and tika owner mappings')
        for entity in config['phone_entities'].values():
            if not re.fullmatch(r'(device_tracker|person)\.[a-z0-9_]+',entity):
                raise ValueError('Invalid phone presence entity')
    defaults=json.loads((ROOT/'collection/defaults.json').read_text())
    topics=json.loads((ROOT/'collection/excluded-topics.json').read_text())['topics']
    values={k.upper():str(v) for k,v in config.items()}
    values.update(DATE=date, EXCLUDED_TOPICS=', '.join(topics) or '(none)')
    def render(text):
        for key,value in values.items():text=text.replace('{{'+key+'}}',value)
        if re.search(r'\{\{[A-Z_]+\}\}',text):raise ValueError('Unresolved prompt placeholder')
        return text
    question=render((PROMPTS/'collection-question.txt').read_text())
    values['COLLECTION_QUESTION']=question
    output=Path(output);output.mkdir(parents=True,exist_ok=True,mode=0o700)
    output.chmod(0o700)
    def write(name,text):
        p=output/name;p.write_text(text);p.chmod(0o600)
    for name in ('collection-question','codex-question','muse-question','chat-bootstrap','codex-scheduler','deployed-scheduler-2026-11-29'):
        write(name+'.txt',render((PROMPTS/(name+'.txt')).read_text()))
    if use_presence:
        webhook=hashlib.sha256((token+':reminder-presence').encode()).hexdigest()
        template=(ROOT/'home_assistant/personal_reminder_presence.yaml').read_text()
        template=template.replace('url: PI_COMMAND_URL','url: '+json.dumps(config['pi_command_url']))
        template=template.replace('device_tracker.iphone',config['phone_entities']['bishwas']).replace('device_tracker.tikas_iphone_15_pro',config['phone_entities']['tika'])
        # Split top-level sections so existing HA keys are merged, never duplicated.
        command, automation=template.split('\nautomation:\n',1)
        write('ha-rest-command.yaml',command)
        write('ha-automation.yaml',automation)
        write('ha-secrets.yaml','jarvis_command_server_token: '+json.dumps(token)+'\njarvis_reminder_presence_webhook: '+json.dumps(webhook)+'\n')
        write('ha-notification-condition.yaml',"- condition: template\n  value_template: \"{{ trigger.event.data.entity_id != 'automation.jarvis_personal_reminder_presence' }}\"\n")
    else:
        # Remove only generated HA artifacts when re-rendering a timing-only profile.
        for name in ('ha-rest-command.yaml', 'ha-automation.yaml', 'ha-secrets.yaml', 'ha-notification-condition.yaml'):
            (output/name).unlink(missing_ok=True)
    env={'JARVIS_REMINDER_REQUIRE_PRESENCE':'true' if use_presence else 'false',
         'JARVIS_REMINDERS_ENABLED':'true','JARVIS_REMINDER_DIRECT':'true' if defaults['direct_announcements'] else 'false',
         'JARVIS_REMINDER_TIMEZONE':defaults['timezone'],'JARVIS_REMINDER_DEVICES':','.join(config['allowed_devices']),
         'JARVIS_REMINDER_HA_URL':config.get('ha_url', '').rstrip('/'),'JARVIS_HASSMIC_FOLLOWUP_WAIT_SECONDS':str(defaults['reply_initial_silence_seconds']),
         'JARVIS_COMMAND_SERVER_TOKEN':token}
    write('pi-reminders.env',''.join(k+'='+shlex.quote(v)+'\n' for k,v in env.items()))
    write('automation-settings.json',json.dumps({'kind':'heartbeat','name':defaults['collector']['name'],
          'status':'ACTIVE','rrule':defaults['collector']['rrule'],'timezone':defaults['timezone'],
          'targetThreadId':config['collector_thread_id'],'prompt_file':'codex-scheduler.txt'},indent=2)+'\n')
    from scripts.activate_reminder_cron import schedule_lines
    write('pi-crontab.txt','\n'.join(schedule_lines(config['pi_repo'], config['scheduled_device']))+'\n')
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=ROOT/'collection/installation.local.json')
    parser.add_argument('--output',type=Path,default=ROOT/'collection/generated')
    parser.add_argument('--date',default='[today in America/New_York]')
    args=parser.parse_args()
    out=render_setup(json.loads(args.config.read_text()),args.output,os.environ.get('JARVIS_COMMAND_SERVER_TOKEN',''),args.date)
    print('Rendered setup bundle at',out,'(contains secrets; do not commit or paste into chat).')

if __name__=='__main__':main()
