"""Durable reminder inbox and consent state machine; no cloud/backend calls."""
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

UTC = timezone.utc
YES = {'yes', 'yes please', 'yeah', 'sure', 'go ahead', 'okay', 'ok', 'please do'}


def stamp(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('timestamps must include a timezone')
    return result


class Reminders:
    def __init__(self, root, now=None, zone='America/New_York', allowed=('echo-1', 'echo-3'), refresh_presence=None, require_presence=True):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.now = now or (lambda: datetime.now(UTC))
        self.zone = ZoneInfo(zone)
        self.allowed = allowed
        self.refresh_presence = refresh_presence
        self.require_presence = require_presence
        with self.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, body TEXT NOT NULL,
                    revision INTEGER NOT NULL, received TEXT NOT NULL,
                    delivered TEXT, attempted TEXT, attempts INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS reminder_receipts (token TEXT PRIMARY KEY,
                    response TEXT NOT NULL, heard INTEGER, received TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS presence_refresh (singleton INTEGER PRIMARY KEY, request_id TEXT);
                CREATE TABLE IF NOT EXISTS presence (owner TEXT PRIMARY KEY, home INTEGER, received TEXT);
                CREATE TABLE IF NOT EXISTS offers (token TEXT PRIMARY KEY, item_id TEXT, revision INTEGER,
                    device TEXT, expires TEXT, state TEXT);
            ''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.root / 'state.sqlite3', timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def ingest(self, items):
        if not isinstance(items, list) or len(items) > 500:
            raise ValueError('items must be a list of at most 500 records')
        clean = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('item must be an object')
            if not re.fullmatch(r'[a-zA-Z0-9_.:-]{1,160}', str(item.get('id', ''))):
                raise ValueError('invalid stable item id')
            if item.get('owner') not in ('bishwas', 'tika'):
                raise ValueError('owner must be known')
            if item.get('category') not in ('confirmed', 'unsure'):
                raise ValueError('category must be confirmed or unsure')
            if item.get('status') not in ('open', 'done', 'cancelled'):
                raise ValueError('status must be open, done or cancelled')
            if type(item.get('revision')) is not int or item['revision'] < 1:
                raise ValueError('revision must be a positive integer')
            if type(item.get('sensitive')) is not bool:
                raise ValueError('sensitive must be boolean')
            if not isinstance(item.get('text'), str) or not 1 <= len(item['text']) <= 600:
                raise ValueError('text must contain 1 to 600 characters')
            if not isinstance(item.get('source'), str) or not 1 <= len(item['source']) <= 1000:
                raise ValueError('source evidence is required')
            for key in ('first_discussed_at', 'verified_at', 'expires_at'):
                stamp(item[key])
            if stamp(item['verified_at']) > self.now() + timedelta(minutes=5):
                raise ValueError('verified_at is in the future')
            if stamp(item['first_discussed_at']) > self.now() + timedelta(minutes=5):
                raise ValueError('first_discussed_at is in the future')
            for key in ('due_at', 'warn_at'):
                if item.get(key):
                    stamp(item[key])
            if item['category'] == 'confirmed' and not item.get('due_at'):
                raise ValueError('confirmed items require a due time; uncertain dates stay unsure')
            if len(json.dumps(item)) > 5000:
                raise ValueError('item is too large')
            clean.append(item)
        if len({i['id'] for i in clean}) != len(clean):
            raise ValueError('duplicate ids in batch')
        with self.db() as db:
            for item in clean:
                old = db.execute('SELECT * FROM items WHERE id=?', (item['id'],)).fetchone()
                if old and item['revision'] < old['revision']:
                    raise ValueError('cannot roll back revision')
                # Never reopen a completed/cancelled source on a same-revision replay.
                if old and item['revision'] == old['revision']:
                    previous = json.loads(old['body'])
                    if previous['status'] != 'open' and item['status'] == 'open':
                        raise ValueError('reopening requires an explicit new revision')
                if not old:
                    db.execute('INSERT INTO items(id,body,revision,received) VALUES(?,?,?,?)',
                               (item['id'], json.dumps(item), item['revision'], self.now().isoformat()))
                else:
                    reset = item['revision'] > old['revision']
                    db.execute('UPDATE items SET body=?,revision=?,received=?,delivered=?,attempted=?,attempts=? WHERE id=?',
                               (json.dumps(item), item['revision'], self.now().isoformat(),
                                None if reset else old['delivered'], None if reset else old['attempted'],
                                0 if reset else old['attempts'], item['id']))
                    db.execute("UPDATE offers SET state='cancelled' WHERE item_id=? AND (revision!=? OR ?!='open')",
                               (item['id'], item['revision'], item['status']))
            self._export(db)
        return {'ok': True, 'merged': len(clean)}

    def _export(self, db):
        # One writer lock covers both views. SQLite is authoritative for delivery;
        # a reader must not derive acknowledgements from these rebuildable lists.
        rows = [json.loads(row['body']) for row in db.execute('SELECT body FROM items ORDER BY id')]
        for category in ('confirmed', 'unsure'):
            path = self.root / category / 'items.json'
            path.parent.mkdir(exist_ok=True, mode=0o700)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps({'schema_version': 1, 'items': [r for r in rows if r['category'] == category]}, indent=2) + '\n')
            tmp.chmod(0o600)
            tmp.replace(path)

    def presence(self, payload):
        # Fail closed: omitted, unknown and unavailable owners are all away.
        values = payload.get('owners', {})
        if not isinstance(values, dict):
            raise ValueError('owners must be an object')
        observed = stamp(payload['observed_at'])
        if abs((self.now() - observed).total_seconds()) > 120:
            raise ValueError('stale presence observation')
        with self.db() as db:
            for owner in ('bishwas', 'tika'):
                db.execute('INSERT OR REPLACE INTO presence VALUES(?,?,?)',
                           (owner, int(values.get(owner) is True), observed.isoformat()))
            if payload.get('request_id'):
                db.execute('INSERT OR REPLACE INTO presence_refresh VALUES(1,?)', (str(payload['request_id']),))
        return {'ok': True}

    def eligible(self, db, row, *, consent=False):
        now = self.now()
        local = now.astimezone(self.zone)
        item = json.loads(row['body'])
        if not 8 <= local.hour < 21 or item['status'] != 'open' or row['delivered']:
            return False
        if stamp(item['expires_at']) <= now or now - stamp(item['verified_at']) > timedelta(hours=36):
            return False
        if self.require_presence:
            presence = db.execute('SELECT * FROM presence WHERE owner=?', (item['owner'],)).fetchone()
            if not presence or not presence['home'] or not 0 <= (now - stamp(presence['received'])).total_seconds() <= 180:
                return False
        if not consent and row['attempted'] and stamp(row['attempted']).astimezone(self.zone).date() == local.date():
            return False
        if item['category'] == 'unsure':
            if not consent and row['attempts'] >= 3:
                return False
            age = now - stamp(item['first_discussed_at'])
            return timedelta(hours=6) <= age <= timedelta(days=14)
        due = stamp(item['due_at'])
        due_day = due.astimezone(self.zone).date()
        return due_day in (local.date(), local.date() + timedelta(days=1)) or (
            item.get('warn_at') and stamp(item['warn_at']) <= now <= due)

    def tick(self, dispatch, device=None):
        if device is not None and device not in self.allowed:
            return {'ok': False, 'error': 'speaker not allowed'}
        if self.require_presence and self.refresh_presence and not self.refresh_presence(self):
            return {'ok': True, 'offered': False, 'reason': 'presence_refresh_failed'}
        status = dispatch({'command': 'status'})
        devices = status.get('devices', {})
        available = [d for d in self.allowed if (device is None or d == device) and devices.get(d, {}).get('echo_connected')
                     and not devices[d].get('pending_announcements') and not devices[d].get('stand_down_seconds')]
        if not available:
            return {'ok': True, 'offered': False, 'reason': 'no_allowed_speaker'}
        with self.db() as db:
            now = self.now()
            if db.execute("SELECT 1 FROM offers WHERE expires>? AND state IN ('queued','offered','speaking')", (now.isoformat(),)).fetchone():
                return {'ok': True, 'offered': False, 'reason': 'pending_offer'}
            candidates = sorted(db.execute('SELECT * FROM items').fetchall(),
                                key=lambda r: (json.loads(r['body'])['category'],
                                               json.loads(r['body']).get('due_at') or '', r['id']))
            for row in candidates:
                if not self.eligible(db, row):
                    continue
                item = json.loads(row['body'])
                token = uuid.uuid4().hex
                # Rotate eligible devices across offers; never broadcast the same item.
                count = db.execute('SELECT count(*) FROM offers').fetchone()[0]
                device = available[count % len(available)]
                db.execute('INSERT INTO offers VALUES(?,?,?,?,?,?)',
                           (token, row['id'], row['revision'], device, (now + timedelta(minutes=2)).isoformat(), 'queued'))
                result = dispatch({'command': 'speak', 'device_id': device, 'text': f"{item['owner'].title()}, would you like your update?",
                                   'followup': True, 'one_reply': True, 'reminder_token': token})
                if not result.get('ok'):
                    db.execute("UPDATE offers SET state='failed' WHERE token=?", (token,))
                    return result
                return {'ok': True, 'offered': True, 'device_id': device}
        return {'ok': True, 'offered': False, 'reason': 'nothing_eligible'}

    def offer(self, token, device, *, answer=None):
        with self.db() as db:
            offer = db.execute('SELECT * FROM offers WHERE token=?', (token,)).fetchone()
            expected = 'queued' if answer is None else 'offered'
            if not offer or offer['device'] != device or offer['state'] != expected or stamp(offer['expires']) <= self.now():
                return None
            row = db.execute('SELECT * FROM items WHERE id=?', (offer['item_id'],)).fetchone()
            if not row or row['revision'] != offer['revision'] or not self.eligible(db, row, consent=True):
                db.execute("UPDATE offers SET state='cancelled' WHERE token=?", (token,))
                return None
            item = json.loads(row['body'])
            if answer is None:
                db.execute("UPDATE offers SET state='offered' WHERE token=?", (token,))
                db.execute('UPDATE items SET attempted=?,attempts=attempts+1 WHERE id=?', (self.now().isoformat(), row['id']))
                return f"{item['owner'].title()}, would you like your update?"
            normalized = re.sub(r'[^a-z ]', '', answer.lower()).strip()
            if normalized not in YES:
                db.execute("UPDATE offers SET state='declined' WHERE token=?", (token,))
                return None
            # Reserve before audio: a crash/uncertain playback never repeats private text.
            db.execute("UPDATE offers SET state='speaking' WHERE token=?", (token,))
            db.execute('UPDATE items SET delivered=? WHERE id=?', ('uncertain:' + self.now().isoformat(), row['id']))
            if item['sensitive']:
                return f"{item['owner'].title()}, you have a private reminder. Please check the original message on your phone."
            prefix = 'An idea you were considering: ' if item['category'] == 'unsure' else ''
            return prefix + item['text']

    def reserve_direct(self, token, device):
        """Reserve once before direct audio; retain uncertain delivery on failure."""
        with self.db() as db:
            offer = db.execute('SELECT * FROM offers WHERE token=?', (token,)).fetchone()
            if not offer or offer['device'] != device or offer['state'] != 'queued' or stamp(offer['expires']) <= self.now():
                return None
            row = db.execute('SELECT * FROM items WHERE id=?', (offer['item_id'],)).fetchone()
            if not row or row['revision'] != offer['revision'] or not self.eligible(db, row):
                return None
            item = json.loads(row['body'])
            count = db.execute('SELECT count(*) FROM offers').fetchone()[0]
            intros = ('{name}, you have a reminder.', 'Hey {name}, a quick reminder for you.',
                      'Hello {name}, here is your reminder.', '{name}, a reminder is coming up.')
            intro = intros[(count - 1) % len(intros)].format(name=item['owner'].title())
            db.execute("UPDATE offers SET state='speaking' WHERE token=?", (token,))
            db.execute('UPDATE items SET delivered=?,attempted=?,attempts=attempts+1 WHERE id=?',
                       ('uncertain:' + self.now().isoformat(), self.now().isoformat(), item['id']))
            prefix = 'An idea you were considering: ' if item['category'] == 'unsure' else ''
            return intro, prefix + item['text']

    def valid_playback(self, token, device, state):
        """Recheck after synthesis, immediately before audio can leave the Pi."""
        with self.db() as db:
            offer = db.execute('SELECT * FROM offers WHERE token=?', (token,)).fetchone()
            if not offer or offer['device'] != device or offer['state'] != state or stamp(offer['expires']) <= self.now():
                return False
            row = db.execute('SELECT * FROM items WHERE id=?', (offer['item_id'],)).fetchone()
            if not row or row['revision'] != offer['revision']:
                return False
            row = dict(row)
            if state == 'speaking':
                row['delivered'] = None  # This token owns the uncertain-delivery reservation.
            return bool(self.eligible(db, row, consent=True))

    def delivered(self, token):
        with self.db() as db:
            offer = db.execute("SELECT * FROM offers WHERE token=? AND state='speaking'", (token,)).fetchone()
            if offer:
                db.execute("UPDATE offers SET state='delivered' WHERE token=?", (token,))
                db.execute('UPDATE items SET delivered=? WHERE id=? AND revision=?',
                           (self.now().isoformat(), offer['item_id'], offer['revision']))

    def record_reply(self, token, device, response, heard):
        with self.db() as db:
            offer = db.execute("SELECT * FROM offers WHERE token=? AND device=? AND state='delivered'", (token, device)).fetchone()
            if not offer:
                return False
            db.execute('INSERT OR REPLACE INTO reminder_receipts VALUES(?,?,?,?)',
                       (token, response, heard, self.now().isoformat()))
            return True

    def next_requested(self, previous_token, device):
        """Select another unread item for the owner of this local conversation."""
        if self.require_presence and self.refresh_presence and not self.refresh_presence(self):
            return None
        with self.db() as db:
            previous = db.execute("SELECT items.body FROM offers JOIN items ON items.id=offers.item_id WHERE token=? AND device=? AND offers.state='delivered'",
                                  (previous_token, device)).fetchone()
            if not previous or device not in self.allowed:
                return None
            owner = json.loads(previous['body'])['owner']
            if db.execute("SELECT 1 FROM offers WHERE expires>? AND state IN ('queued','offered','speaking')", (self.now().isoformat(),)).fetchone():
                return None
            rows = sorted(db.execute('SELECT * FROM items').fetchall(),
                          key=lambda r: (json.loads(r['body'])['category'], json.loads(r['body']).get('due_at') or '', r['id']))
            for row in rows:
                item = json.loads(row['body'])
                if item['owner'] != owner or not self.eligible(db, row):
                    continue
                token = uuid.uuid4().hex
                db.execute('INSERT INTO offers VALUES(?,?,?,?,?,?)',
                           (token, item['id'], item['revision'], device,
                            (self.now()+timedelta(minutes=2)).isoformat(), 'queued'))
                return token
            return None

    def status(self):
        with self.db() as db:
            return {'ok': True, 'items': db.execute('SELECT count(*) FROM items').fetchone()[0],
                    'delivery_states': [dict(r) for r in db.execute('SELECT state,count(*) AS count FROM offers GROUP BY state')],
                    'presence': [dict(r) for r in db.execute('SELECT * FROM presence')]}


def service():
    from config import REMINDER_DIR, REMINDER_TIMEZONE, REMINDER_DEVICES, REMINDER_REQUIRE_PRESENCE
    from reminder_presence import refresh
    return Reminders(REMINDER_DIR, zone=REMINDER_TIMEZONE, allowed=REMINDER_DEVICES, refresh_presence=refresh,
                     require_presence=REMINDER_REQUIRE_PRESENCE)


def handle_command(payload, dispatch):
    command = payload.get('command', '')
    if not isinstance(command, str) or not command.startswith('reminder_'):
        return None
    from config import REMINDERS_ENABLED
    if not REMINDERS_ENABLED:
        return {'ok': False, 'error': 'reminders disabled'}
    store = service()
    try:
        if command == 'reminder_presence':
            return store.presence(payload)
        if command == 'reminder_import':
            return store.ingest(payload.get('items'))
        if command == 'reminder_tick':
            return store.tick(dispatch, device=payload.get('device_id'))
        if command == 'reminder_status':
            return store.status()
        return {'ok': False, 'error': 'unknown reminder command'}
    except (ValueError, KeyError, TypeError) as exc:
        return {'ok': False, 'error': str(exc)}
