"""Terminal clipboard, bracketed paste, and public progress messages."""
import base64
import curses
import os
import shutil
import subprocess
import sys


def clipboard(write=None):
    name = ('pbpaste' if write is None else 'pbcopy')
    if sys.platform != 'darwin':
        if os.getenv('WAYLAND_DISPLAY'):
            name = 'wl-paste' if write is None else 'wl-copy'
        else:
            name = 'xclip'
    if not shutil.which(name):
        raise OSError('Clipboard unavailable')
    cmd = [name]
    if name == 'xclip':
        cmd += ['-selection', 'clipboard', '-o' if write is None else '-i']
    elif name == 'wl-paste':
        cmd.append('--no-newline')
    return subprocess.run(cmd, input=write, text=True, check=True, timeout=2,
                          stdout=subprocess.PIPE if write is None else subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).stdout


def copy(text, packet):
    ok = False
    try:
        clipboard(text)
        ok = True
    except (OSError, UnicodeError, subprocess.SubprocessError):
        pass
    if not ok or os.getenv('SSH_TTY') or os.getenv('TMUX'):
        data = base64.b64encode(text.encode()).decode()
        if len(data) <= 100000:
            sys.stdout.write(packet('\033]52;c;' + data + '\a'))
            sys.stdout.flush()
    return ok


def clean(text):
    text = text.replace('\r\n', '\n').replace('\r', '\n').expandtabs(4)
    return ''.join(ch for ch in text if ch == '\n' or ch.isprintable())


# Older macOS ncurses cannot represent button 5. Ask xterm-compatible
# terminals for SGR reports instead, and decode them alongside bracketed paste.
SGR_MOUSE = not hasattr(curses, 'BUTTON5_PRESSED')
WHEEL_DOWN = getattr(curses, 'BUTTON5_PRESSED', 1 << 40)


def sgr_mouse(screen):
    data = ''
    for _ in range(32):
        try:
            ch = screen.get_wch()
        except curses.error:
            return None
        if ch in ('M', 'm'):
            try:
                button, x, y = map(int, data.split(';'))
            except ValueError:
                return None
            code = button & ~28  # Ignore Shift, Meta and Ctrl.
            if ch == 'm':
                mask = curses.BUTTON1_RELEASED if code == 0 else 0
            else:
                mask = {64: curses.BUTTON4_PRESSED, 65: WHEEL_DOWN}.get(code, 0)
            return (0, x-1, y-1, 0, mask)
        if not isinstance(ch, str) or ch not in '0123456789;':
            return None
        data += ch
    return None


def paste_after_escape(screen):
    # ncurses returns the leading ESC separately for an unknown CSI sequence.
    prefix = []
    screen.timeout(50)
    try:
        for expected in '[200~':
            try:
                ch = screen.get_wch()
            except curses.error:
                ch = None
            if ch is not None:
                prefix.append(ch)
            if prefix == ['[', '<']:
                return sgr_mouse(screen)
            if ch != expected:
                for key in reversed(prefix):
                    curses.unget_wch(key)
                return None
        screen.keypad(False)
        screen.timeout(3000)
        chars = []
        while True:
            try:
                ch = screen.get_wch()
            except curses.error:
                return ''
            if isinstance(ch, str):
                chars.append(ch)
                if ch == '~' and ''.join(chars[-6:]) == '\033[201~':
                    return clean(''.join(chars[:-6]))
    finally:
        screen.keypad(True)
        screen.timeout(65)


def commentary(message):
    fallback = message.get('openclawStreamFallback') or {}
    return (message.get('role') == 'assistant' and message.get('display') is not False
            and (message.get('phase') == 'commentary' or fallback.get('source') == 'segment'))


def progress_updates(messages, since):
    updates = []
    for message in reversed(messages):
        if message.get('role') == 'user':
            break
        if not commentary(message) or (message.get('timestamp') or 0) < since:
            continue
        content = message.get('content') or []
        if isinstance(content, str):
            text = content
        else:
            text = '\n'.join(b['text'] for b in content if isinstance(b, dict)
                         and b.get('type') == 'text' and isinstance(b.get('text'), str))
        if text.strip():
            updates.append((message.get('timestamp'), clean(text)))
    return updates[::-1]


def latest_progress(messages, since):
    updates = progress_updates(messages, since)
    return updates[-1][1] if updates else ''


def timeline(messages, notices, expanded, limit):
    # Local command results belong at the gap where they arrived. They
    # must not interrupt the live stream or count as a read receipt.
    gaps = {}
    for index, _, item in notices:
        gaps.setdefault(index, []).append(item)
    output = []
    group = None
    for index, (who, text) in enumerate(messages):
        output.extend((role, body, None) for role, body in gaps.get(index, ()))
        if who != 'Progress':
            group = None
            output.append((who, text, None))
            continue
        if group is None:
            group = len(output)
            steps = []
            key = index
            output.append(None)
        steps.append(text)
        opened = key in expanded
        title = ('▾' if opened else '▸') + f' Progress ({len(steps)})'
        if opened:
            body = '\n\n'.join(f'{n}. {step}' for n, step in enumerate(steps, 1))
        else:
            body = ' '.join(text.split())
            if len(body) > limit:
                body = body[:limit-1] + '…'
        output[group] = (title, body, key)
    output.extend((role, body, None) for role, body in gaps.get(len(messages), ()))
    return output


def active_keys(rows):
    return {r['key'] for r in rows if r.get('key') and
            (r.get('hasActiveRun') or r.get('status') == 'running' or r.get('activeRunIds'))}


def completed_replies(rows, previous):
    # Keep the pre-turn baseline even if the final text arrives before idle.
    running = active_keys(rows)
    for row in rows:
        key = row.get('key')
        if not key or key in running or row.get('visibility') == 'hidden':
            continue
        last = row.get('lastAssistantMessage')
        old = previous.get(key)
        previous[key] = last
        if last and last != old:
            yield row


def sidebar_marker(thinking, unread, selected):
    if thinking:
        return '●◌ ' if unread else ' ◌ '
    return ' ● ' if unread else ' ▸ ' if selected else '   '


def read_revision(row):
    return tuple(row.get(k) for k in ('sessionId', 'lastActivityAt', 'markedUnreadAt',
                                      'lastAssistantMessage'))


def read_request(row, agent, loaded, messages, at_bottom):
    if (not at_bottom or not messages or messages[-1][0] not in ('Old Charlie', 'You')
            or not row.get('unread') or row.get('sharingRole') == 'viewer'
            or loaded != read_revision(row)):
        return None
    params = dict(key=row['key'], agentId=agent, unread=False,
                  expectedMarkedUnreadAt=row.get('markedUnreadAt'))
    if row.get('sessionId'):
        params['expectedSessionId'] = row['sessionId']
    return params
