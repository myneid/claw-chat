"""Pass pane bytes to Tabby and handle raw ClawChat OSC 7501 forms separately."""
import base64
import json
import re
import subprocess
import sys
import threading
import time

import blink_questions as b


PREFIX = b'\x1b]7501;state=question:app=ClawChat:'
END = b'\x1b\\'
LIMIT = 8192


def packet(target, record):
    form = b.form_for(record)
    if not form:
        return None
    data = json.dumps([record['id'], form], ensure_ascii=False, separators=(',', ':')).encode()
    raw = PREFIX + b'id=' + target.encode() + b':form=' + base64.b64encode(data) + END
    return raw.decode() if len(raw) <= LIMIT else None


def scan(source, sink, receive):
    tail = b''
    while chunk := source.read1(32768):
        sink.write(chunk)
        sink.flush()
        data = tail + chunk
        for match in re.finditer(rb'(?<!\x1b)' + re.escape(PREFIX) +
                                 rb'id=clawchat/[0-9]+/[0-9]+:form=([A-Za-z0-9+/=]+)\x1b\\', data):
            if match.end() > len(tail) and len(match[0]) <= LIMIT:
                receive(match[1])
        tail = data[-LIMIT:]


def relay(key, form):
    record = b.gateway('question.get', {'id': key})['question']
    if (record['id'] == key and b.pending(record, record['sessionKey'], 0)
            and form and form == b.form_for(record)):
        b.forward(record, form, threading.Event(), time.time()+600)


def main():
    slots = threading.BoundedSemaphore(4)
    seen = {}

    def worker(key, form):
        try:
            relay(key, form)
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
            pass
        finally:
            slots.release()

    def receive(encoded):
        try:
            key, form = json.loads(base64.b64decode(encoded, validate=True))
        except (ValueError, TypeError):
            return
        now = time.monotonic()
        if not isinstance(key, str) or now < seen.get(key, 0) or not slots.acquire(False):
            return
        seen[key] = now + 600
        if len(seen) > 256:
            del seen[next(iter(seen))]
        threading.Thread(target=worker, args=(key, form), daemon=True).start()

    scan(sys.stdin.buffer, sys.stdout.buffer, receive)


if __name__ == '__main__':
    main()
