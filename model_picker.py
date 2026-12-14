"""Session model controls for the curses client."""
import curses as c
import chat_controls as controls
import json
import subprocess

DEMO_MODELS = ['demo/standard', 'demo/compact']


def current_model(row):
    active = row.get('activeModel')
    model = active or row.get('model')
    provider = row.get('activeModelProvider') if active else row.get('modelProvider')
    if model and provider and not model.startswith(provider + '/'):
        return provider + '/' + model
    return model or 'unknown'


def rpc(method, params):
    result = subprocess.run(['openclaw', 'gateway', 'call', method, '--params',
                             json.dumps(params), '--json'], capture_output=True, text=True, timeout=20)
    if result.returncode:
        raise ValueError(result.stderr.strip()[-300:] or 'Gateway request failed')
    return json.loads(result.stdout)


def available_models(sid):
    rows = rpc('models.list', {'sessionKey': sid})['models']
    return list(dict.fromkeys(r['provider'] + '/' + r['id'] for r in rows
                              if r.get('provider') and r.get('id')))


def choose(screen, options, current):
    """Return a clicked/confirmed model, or None on cancel. No Gateway writes here."""
    if not options:
        raise ValueError('No models available for this session')
    pos = options.index(current) if current in options else 0
    first = 0
    while True:
        h, w = screen.getmaxyx()
        if h < 5 or w < 16:
            raise ValueError('Terminal too small for model picker')
        height = min(len(options), h-4)
        width = min(w-2, max(38, max(map(len, options))+5))
        top, left = (h-height-2)//2, (w-width)//2
        first = min(max(first, pos-height+1), pos, len(options)-height)
        def line(y, value, attr=0):
            screen.addnstr(y, left, value.ljust(width), width, attr)
        line(top, ' Select model', c.A_BOLD | c.A_REVERSE)
        for i in range(height):
            model = options[first+i]
            line(top+1+i, (' * ' if model == current else '   ')+model,
                 c.A_REVERSE if first+i == pos else c.A_NORMAL)
        line(top+height+1, ' Click / Enter · Esc cancel', c.A_REVERSE)
        screen.refresh()
        try: key = screen.get_wch()
        except c.error: continue
        if key == '\x1b':
            key = controls.paste_after_escape(screen)
            if not isinstance(key, tuple): return None
        if key in ('\n', '\r', c.KEY_ENTER): return options[pos]
        if key == c.KEY_MOUSE or isinstance(key, tuple):
            try: _, x, y, _, button = key if isinstance(key, tuple) else c.getmouse()
            except c.error: continue
            if button & getattr(c, 'BUTTON4_PRESSED', 0): key = c.KEY_UP
            elif button & controls.WHEEL_DOWN: key = c.KEY_DOWN
            elif (button & (c.BUTTON1_CLICKED | c.BUTTON1_RELEASED) and
                  left <= x < left+width and top < y <= top+height):
                return options[first+y-top-1]
        delta = {c.KEY_UP:-1, c.KEY_DOWN:1, c.KEY_PPAGE:-height, c.KEY_NPAGE:height}.get(key, 0)
        pos = min(len(options)-1, max(0, pos+delta))
