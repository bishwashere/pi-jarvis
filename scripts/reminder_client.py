"""Local authenticated cron/client. Import JSON from stdin; never print token."""
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import COMMAND_SERVER_PORT, COMMAND_SERVER_TOKEN

payload = {'command': 'reminder_' + sys.argv[1]}
if sys.argv[1] == 'tick' and len(sys.argv) > 2:
    payload['device_id'] = sys.argv[2]
if sys.argv[1] == 'import':
    payload['items'] = json.load(sys.stdin)['items']
request = Request(f'http://127.0.0.1:{COMMAND_SERVER_PORT}/command',
                  data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json', 'X-Jarvis-Token': COMMAND_SERVER_TOKEN})
with urlopen(request, timeout=15) as response:
    result = json.load(response)
print(json.dumps(result))
if not result.get('ok'):
    sys.exit(1)
