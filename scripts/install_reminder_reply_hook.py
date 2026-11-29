from pathlib import Path
import sys
p=Path(sys.argv[1])/'hassmic_jarvis.py';s=p.read_text()
def change(before,after):
 global s
 if after in s:return
 assert s.count(before)==1, before
 s=s.replace(before,after)
change('    reminder_token = None\n    local_context = None','    reminder_token = None\n    reminder_reply_token = None\n    local_context = None')
change('''                        try:
                            deliver(service(), reminder_token, device_id(), directory, synthesize, play, wire)
                        finally:
                            announcements.pending.task_done()
                            reminder_token = None
                            followup = False
                        continue''','''                        followup = False
                        reminder_reply_token = None
                        try:
                            if deliver(service(), reminder_token, device_id(), directory, synthesize, play, wire):
                                reminder_reply_token = reminder_token
                                followup = True
                                one_reply = True
                        finally:
                            announcements.pending.task_done()
                            reminder_token = None
                        continue''')
change('        if not followup:\n            reminder_token = None','        if not followup:\n            reminder_reply_token = None\n            reminder_token = None')
change('            if reminder_token:\n                from personal_reminders import service','''            if reminder_reply_token:
                from personal_reminders import service
                from device_context import device_id
                from reminder_replies import respond
                handled = respond(service(), reminder_reply_token, device_id(), text,
                                  directory, synthesize, play, wire)
                reminder_reply_token = None
                if handled:
                    followup = False
                    turns += 1
                    continue
            if reminder_token:
                from personal_reminders import service''')
p.write_text(s)
