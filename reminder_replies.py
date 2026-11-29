"""Local reminder replies; no cloud turn or invented task completion."""
import re
from pathlib import Path
from reminder_audio import deliver


def interpret(text):
    value = re.sub(r'[^a-z0-9 ]', '', text.lower()).strip()
    words = {'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10}
    match = re.search(r'\b(?:give|read|tell|play)(?: me)? (\d+|one|two|three|four|five|six|seven|eight|nine|ten) (?:more |next )?reminders?\b', value)
    if match:
        count = words.get(match[1]) or int(match[1])
        if count > 0:
            return 'more', count
    if value in ('more', 'more reminders', 'next reminder', 'another reminder', 'give me more reminders'):
        return 'more', 1
    if re.search(r"\b(?:didnt|did not|couldnt|could not) (?:hear|catch|understand)\b|\b(?:missed|didnt get|did not get) (?:it|that|the reminder)\b", value):
        return 'heard', False
    if re.search(r'\b(?:thanks|thank you|got it|got that|heard it|heard that|understood)\b', value) and not re.search(r'\b(?:not|never|dont|didnt|no)\b', value):
        return 'heard', True
    if value in ('yes','yeah','okay','ok','got it','i got it','heard it','i heard it','thanks','thank you','understood','okay got it','ok got it'):
        return 'heard', True
    if value in ('no','didnt hear it','i didnt hear it','missed it','i missed it','did not hear it'):
        return 'heard', False
    return 'other', None


def classify(text):
    # Local only until the spoken-text destination is approved.
    return interpret(text)


def respond(store, token, device, text, directory, synthesize, play, wire):
    kind, value = classify(text)
    def say(message):
        play(wire, synthesize(message, str(Path(directory)/'reminder-reply.wav')), followup=False)
    if kind == 'heard':
        store.record_reply(token, device, text, int(value))
        say('Got it.' if value else 'Okay, I recorded that you missed it.')
        return True
    if kind == 'more':
        delivered = 0
        for _ in range(value):
            next_token = store.next_requested(token, device)
            if next_token is None:
                break
            if not deliver(store, next_token, device, directory, synthesize, play, wire, requested=True):
                break
            delivered += 1
        if delivered < value:
            say(f'That is all I have eligible for you right now. I read {delivered} more reminders.')
        return True
    return False
