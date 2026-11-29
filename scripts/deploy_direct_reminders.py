"""Install direct reminder mode without replacing unrelated deployed hooks."""
from pathlib import Path
from datetime import datetime,timezone
import shutil,subprocess,py_compile
root=Path('/home/jarvis/jarvis');stage=Path(__file__).resolve().parents[1]
names=['personal_reminders.py','reminder_audio.py','hassmic_jarvis.py','config.py','.env']
backup=root/'backups'/('direct-reminders-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(parents=True)
for name in names:
    if (root/name).exists():shutil.copy2(root/name,backup/name)
try:
    for name in ('personal_reminders.py','reminder_audio.py'):shutil.copy2(stage/name,root/name)
    subprocess.run([str(root/'runtime/venv/bin/python'),str(stage/'scripts/install_direct_reminder_hook.py'),str(root)],check=True)
    for name in names:
        if name.endswith('.py'):py_compile.compile(str(root/name),doraise=True)
    p=root/'.env';lines=p.read_text().splitlines();lines=[x for x in lines if not x.startswith('JARVIS_REMINDER_DIRECT=')];lines.append('JARVIS_REMINDER_DIRECT=true');p.write_text('\n'.join(lines)+'\n');p.chmod(0o600)
except BaseException:
    for name in names:
        if (backup/name).exists():shutil.copy2(backup/name,root/name)
    raise
print('Backup:',backup)
