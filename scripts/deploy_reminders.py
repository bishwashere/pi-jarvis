"""Run on the Pi from a staged package; preserves all unrelated deployed code."""
import os
import py_compile
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
root = Path('/home/jarvis/jarvis')
stage = Path(__file__).resolve().parents[1]
backup = root / 'backups' / ('personal-reminders-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir(parents=True, mode=0o700)
names = ['config.py','hassmic_jarvis.py','echo_devices.py','jarvis_command_server.py','.env',
         'personal_reminders.py','scripts/reminder_client.py','scripts/reminder-client']
for name in names:
    path=root/name
    if path.exists():
        dest=backup/name; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(path,dest)
(backup/'crontab.txt').write_text(subprocess.run(['crontab','-l'],capture_output=True,text=True).stdout)
try:
    for name in ['personal_reminders.py','scripts/reminder_client.py','scripts/reminder-client']:
        (root/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(stage/name,root/name)
    config=root/'config.py'
    if 'REMINDERS_ENABLED =' not in config.read_text():
        with config.open('a') as f: f.write((stage/'reminder_config.txt').read_text())
    subprocess.run([str(root/'runtime/venv/bin/python'),str(stage/'scripts/install_reminder_hooks.py'),str(root)],check=True)
    for name in ['personal_reminders.py','config.py','hassmic_jarvis.py','echo_devices.py','jarvis_command_server.py']:
        py_compile.compile(str(root/name),doraise=True)
    env=root/'.env'
    with env.open('a') as f: f.write('\n# Personal reminder collection; fresh HA presence is mandatory.\nJARVIS_REMINDERS_ENABLED=true\n')
    env.chmod(0o600)
except BaseException:
    for name in names:
        if (backup/name).exists(): shutil.copy2(backup/name,root/name)
    raise
print('BACKUP='+str(backup))
print('Installed; restart and cron activation are separate verification steps.')
