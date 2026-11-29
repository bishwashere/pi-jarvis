"""Upgrade reminder reply handling without replacing other live voice changes."""
from pathlib import Path
from datetime import datetime,timezone
import shutil,subprocess,py_compile
root=Path('/home/jarvis/jarvis');stage=Path(__file__).resolve().parents[1]
names=['personal_reminders.py','reminder_audio.py','reminder_replies.py','hassmic_jarvis.py']
backup=root/'backups'/('reminder-replies-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(parents=True)
for name in names:
    if (root/name).exists():shutil.copy2(root/name,backup/name)
try:
    for name in names[:-1]:shutil.copy2(stage/name,root/name)
    subprocess.run([str(root/'runtime/venv/bin/python'),str(stage/'scripts/install_reminder_reply_hook.py'),str(root)],check=True)
    for name in names:py_compile.compile(str(root/name),doraise=True)
except BaseException:
    for name in names:
        if (backup/name).exists():shutil.copy2(backup/name,root/name)
    raise
print('Backup:',backup)
