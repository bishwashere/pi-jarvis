"""Direct reminder playback, with a soft cue and time to turn attention to it."""
import math
import struct
import wave
from pathlib import Path


def compose(intro_path, body_path, output):
    with wave.open(str(intro_path), 'rb') as f:
        params = f.getparams()
        intro = f.readframes(f.getnframes())
    with wave.open(str(body_path), 'rb') as f:
        if f.getparams()[:3] != params[:3]:
            raise ValueError('Reminder speech formats differ')
        body = f.readframes(f.getnframes())
    if params.nchannels != 1 or params.sampwidth != 2:
        raise ValueError('Reminder cue requires mono 16-bit PCM')
    rate = params.framerate
    cue = []
    for hz in (523.25, 659.25, 783.99):
        n = round(rate * .25)
        cue.extend(round(2600 * math.sin(math.pi * i / (n - 1)) ** 2 *
                         math.sin(2 * math.pi * hz * i / rate)) for i in range(n))
    with wave.open(str(output), 'wb') as f:
        f.setparams(params)
        f.writeframes(struct.pack('<' + 'h' * len(cue), *cue) + bytes(round(rate * .6) * 2) +
                      intro + bytes(rate * 3 * 2) + body)
    return str(output)


def deliver(store, token, device, directory, synthesize, play, wire, *, requested=False):
    message = store.reserve_direct(token, device)
    if message is None:
        return
    intro, body = message
    body_path = synthesize(body, str(Path(directory) / 'reminder-body.wav'))
    if requested:
        path = body_path
    else:
        intro_path = synthesize(intro, str(Path(directory) / 'reminder-intro.wav'))
        path = compose(intro_path, body_path, Path(directory) / 'reminder-direct.wav')
    if store.valid_playback(token, device, 'speaking'):
        play(wire, path, followup=not requested)
        store.delivered(token)
        if requested:
            store.record_reply(token, device, "requested playback", None)
        return True
