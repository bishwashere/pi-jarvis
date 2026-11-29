"""Narrow upgrade: preserve deployed wake and arrival changes."""
from pathlib import Path
import sys
root = Path(sys.argv[1])
p = root / 'hassmic_jarvis.py'
s = p.read_text()
anchor = '                    prompt = service().offer(reminder_token, device_id())'
hook = '''                    from config import REMINDER_DIRECT
                    if REMINDER_DIRECT:
                        from reminder_audio import deliver
                        try:
                            deliver(service(), reminder_token, device_id(), directory, synthesize, play, wire)
                        finally:
                            announcements.pending.task_done()
                            reminder_token = None
                            followup = False
                        continue
'''
if hook not in s and 'reminder_reply_token = reminder_token' not in s:
    assert s.count(anchor) == 1, 'Expected exactly one reminder hook'
    p.write_text(s.replace(anchor, hook + anchor))
p = root / 'config.py'
if 'REMINDER_DIRECT =' not in p.read_text():
    with p.open('a') as f:
        f.write("\nREMINDER_DIRECT = _env_bool('JARVIS_REMINDER_DIRECT', False)\n")
