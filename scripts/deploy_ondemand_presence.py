from pathlib import Path
from datetime import datetime,timezone
import shutil,py_compile,os
# Historical upgrade helper; fresh installs use docs/personal-reminders/SETUP.md.
ha_url=os.environ.get("JARVIS_REMINDER_HA_URL", "").rstrip("/")
if not ha_url.startswith(("http://", "https://")):
    raise SystemExit("Set JARVIS_REMINDER_HA_URL to this installation Home Assistant URL first")
root=Path('/home/jarvis/jarvis');stage=Path(__file__).resolve().parents[1]
backup=root/'backups'/('ondemand-presence-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(parents=True)
for name in ('personal_reminders.py','reminder_presence.py','.env'):
    if (root/name).exists():shutil.copy2(root/name,backup/name)
for name in ('personal_reminders.py','reminder_presence.py'):
    py_compile.compile(str(stage/name),doraise=True);shutil.copy2(stage/name,root/name)
p=root/'.env';lines=[x for x in p.read_text().splitlines() if not x.startswith('JARVIS_REMINDER_HA_URL=')];lines.append('JARVIS_REMINDER_HA_URL='+ha_url);p.write_text('\n'.join(lines)+'\n');p.chmod(0o600)
print('Backup:',backup)
