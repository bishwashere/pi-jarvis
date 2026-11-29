"""Replace only reminder entries; Pi must use America/New_York local time."""
import subprocess
from datetime import datetime,timezone
from pathlib import Path

def schedule_lines(root=None, device=None):
    import json, shlex, re
    repo=Path(__file__).resolve().parents[1]
    defaults=json.loads((repo/'collection/defaults.json').read_text())
    root=str(root or repo)
    device=device or defaults['scheduled_device']
    if not Path(root).is_absolute() or any(c in root for c in '\n\r%'):
        raise ValueError('Invalid cron repository path')
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',device):raise ValueError('Invalid device ID')
    client=shlex.quote(str(Path(root)/'scripts/reminder-client'))
    log=shlex.quote(str(Path(root)/'logs/reminder-check.log'))
    return [f"{r['minute']} {r['hours']} * * {r['days']} {client} tick {device} >> {log} 2>&1 # jarvis-personal-reminders"
            for r in defaults['pi_schedule']]

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--device',default=None)
    args=parser.parse_args()
    lines=schedule_lines(args.root,args.device)
    zone=subprocess.check_output(['timedatectl','show','--property=Timezone','--value'],text=True).strip()
    if zone!='America/New_York':raise RuntimeError('Expected Pi timezone America/New_York, got '+zone)
    result=subprocess.run(['crontab','-l'],capture_output=True,text=True)
    if result.returncode not in (0,1):raise RuntimeError('Cannot inspect crontab')
    previous=result.stdout
    (args.root/'backups').mkdir(parents=True,exist_ok=True)
    backup=(args.root/'backups')/('reminder-schedule-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.crontab')
    backup.write_text(previous)
    kept=[line for line in previous.splitlines() if '# jarvis-personal-reminders' not in line]
    subprocess.run(['crontab','-'],input='\n'.join(kept+lines)+'\n',text=True,check=True)
    print(subprocess.check_output(['crontab','-l'],text=True))
