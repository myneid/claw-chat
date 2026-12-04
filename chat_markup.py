"""Small, dependency-free Markdown subset for terminal chat messages."""
import curses as c
import re
from itertools import groupby
from textwrap import wrap

INLINE = re.compile(r'(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|(?<!\w)_[^_\s][^_]*_(?!\w))')

def formatted_lines(message, width):
    fence = None
    result = []
    for raw in message.split('\n'):
        line = ''.join(ch for ch in raw.expandtabs(4) if ch.isprintable())
        marker = re.match(r'^\s*(`{3,}|~{3,})(.*)$', line)
        if marker and (not fence or (marker[1].startswith(fence) and not marker[2].strip())):
            fence = None if fence else marker[1]
            continue
        base = c.A_NORMAL
        if fence:
            parts = [(line, base)]
        else:
            heading = re.match(r'^#{1,6}\s+(.+)', line)
            if heading: line, base = heading[1], c.A_BOLD
            line = re.sub(r'^(\s*)[-*+]\s+', r'\1• ', line)
            line = re.sub(r'^>\s?', '│ ', line)
            parts = []
            for i, token in enumerate(INLINE.split(line)):
                attr = base
                if i % 2:
                    if token.startswith('`'): token, attr = token[1:-1], attr | c.A_UNDERLINE
                    elif token.startswith(('**','__')): token, attr = token[2:-2], attr | c.A_BOLD
                    else: token, attr = token[1:-1], attr | getattr(c,'A_ITALIC',c.A_UNDERLINE)
                parts.append((token,attr))
        text = ''.join(t for t,a in parts)
        styles = [a for t,a in parts for _ in t]
        lines = ([text[i:i+width] for i in range(0,len(text),width)] if fence else wrap(text,width)) or ['']
        pos = 0
        for fragment in lines:
            pos = text.index(fragment,pos)
            runs = [(pos0,chunk,attr) for pos0,chunk,attr in spans(fragment,styles[pos:pos+len(fragment)])]
            result.append((fragment,runs))
            pos += len(fragment)
    return result or [('',[])]

def spans(text,styles):
    pos = 0
    for attr,items in groupby(zip(text,styles),key=lambda item:item[1]):
        chunk = ''.join(ch for ch,_ in items)
        yield pos,chunk,attr
        pos += len(chunk)
