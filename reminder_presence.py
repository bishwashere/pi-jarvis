"""Request a correlated HA presence snapshot only during reminder activity."""
import hashlib
import json
import time
import uuid
from urllib.request import Request,urlopen


def refresh(store):
    from config import COMMAND_SERVER_TOKEN
    import os
    base=os.environ.get('JARVIS_REMINDER_HA_URL','').rstrip('/')
    if not base or not COMMAND_SERVER_TOKEN:
        return False
    key=hashlib.sha256((COMMAND_SERVER_TOKEN+':reminder-presence').encode()).hexdigest()
    request_id=uuid.uuid4().hex
    try:
        req=Request(base+'/api/webhook/'+key,data=json.dumps({'request_id':request_id}).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=4) as response:
            if response.status!=200:return False
        end=time.monotonic()+4
        while time.monotonic()<end:
            with store.db() as db:
                row=db.execute('SELECT request_id FROM presence_refresh WHERE singleton=1').fetchone()
            if row and row['request_id']==request_id:return True
            time.sleep(.1)
    except Exception:
        return False
    return False
