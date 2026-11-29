from pathlib import Path
from datetime import datetime,timezone
import shutil,subprocess,py_compile
root=Path('/home/jarvis/jarvis');stage=Path(__file__).resolve().parents[1]
names=['personal_reminders.py','scripts/reminder_client.py','scripts/activate_reminder_cron.py']
backup=root/'backups'/('midday-reminders-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(parents=True)
for name in names:
    if (root/name).exists():
        dest=backup/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/name,dest)
for name in names:
    py_compile.compile(str(stage/name),doraise=True);shutil.copy2(stage/name,root/name)
print('Backup:',backup)
