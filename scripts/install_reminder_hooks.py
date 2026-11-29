"""Apply narrow, idempotent hooks while preserving deployed voice changes."""
from pathlib import Path
import sys
root = Path(sys.argv[1])

def edit(name, replacements):
    path = root / name
    value = path.read_text()
    for before, after in replacements:
        if after in value:
            continue
        if before.strip() == 'from voice_setup import is_setup_command, run_setup' and 'reply = store.offer(reminder_token' in value:
            continue
        if value.count(before) != 1:
            raise RuntimeError(f'{name}: expected one hook anchor')
        value = value.replace(before, after)
    path.write_text(value)

edit('jarvis_command_server.py', [("                from quick_responses import handle_cache_command\n                result = handle_cache_command(payload)",
"                from personal_reminders import handle_command\n                result = handle_command(payload, command_handler)\n                from quick_responses import handle_cache_command\n                if result is None:\n                    result = handle_cache_command(payload)")])
edit('echo_devices.py', [("self.queues[identifier].handle({'text':text, 'followup':followup, **options})",
"self.queues[identifier].handle({'text':text, 'followup':followup, **options,\n                    **({'reminder_token': payload['reminder_token']} if 'reminder_token' in payload else {})})")])
edit('hassmic_jarvis.py', [
("            self.pending.put_nowait(item)", "            if 'reminder_token' in payload:\n                item = {'text': text, 'followup': True, 'one_reply': True,\n                        'reminder_token': payload['reminder_token']}\n            self.pending.put_nowait(item)"),
("    arrival_prompt = ''\n    local_context = None", "    arrival_prompt = ''\n    reminder_token = None\n    local_context = None"),
("                text = announcement if isinstance(announcement, str) else announcement['text']", "                reminder_token = announcement.get('reminder_token') if isinstance(announcement, dict) else None\n                if reminder_token:\n                    from personal_reminders import service\n                    from device_context import device_id\n                    prompt = service().offer(reminder_token, device_id())\n                    if prompt is None:\n                        announcements.pending.task_done()\n                        reminder_token = None\n                        continue\n                    announcement['text'] = prompt\n                text = announcement if isinstance(announcement, str) else announcement['text']"),
("        if not followup:\n            one_reply = False", "        if not followup:\n            reminder_token = None\n            one_reply = False"),
("            from voice_setup import is_setup_command, run_setup", "            if reminder_token:\n                from personal_reminders import service\n                from device_context import device_id\n                store = service()\n                reply = store.offer(reminder_token, device_id(), answer=text)\n                if reply is not None:\n                    path = synthesize(reply, str(Path(directory) / 'reminder.wav'))\n                    if store.valid_playback(reminder_token, device_id(), 'speaking'):\n                        play(wire, path, followup=False)\n                        store.delivered(reminder_token)\n                    else:\n                        wire.send('error', {'code': 'stt-no-text-recognized'})\n                else:\n                    wire.send('error', {'code': 'stt-no-text-recognized'})\n                reminder_token = None\n                followup = False\n                turns += 1\n                continue\n            from voice_setup import is_setup_command, run_setup")])
print('Reminder hooks installed')

edit('hassmic_jarvis.py', [("                    play(wire, path, followup=listen_after)", "                    if reminder_token and not service().valid_playback(reminder_token, device_id(), 'offered'):\n                        reminder_token = None\n                        followup = False\n                        continue\n                    play(wire, path, followup=listen_after)")])

edit('hassmic_jarvis.py', [("                    play(wire, path, followup=False)\n                    store.delivered(reminder_token)", "                    if store.valid_playback(reminder_token, device_id(), 'speaking'):\n                        play(wire, path, followup=False)\n                        store.delivered(reminder_token)\n                    else:\n                        wire.send('error', {'code': 'stt-no-text-recognized'})")])
