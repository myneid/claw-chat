"""One-use image pastes; keep the bytes out of history, argv and titles."""
import base64
import secrets
import struct
import time
import zlib


class DraftImages:
    def __init__(self):
        self.by_room = {}
        self.pending = None

    def request(self, room):
        token = secrets.token_hex(16)
        self.pending = (room, token, time.monotonic() + 15)
        return '\033]7501;BWImage=' + token + '\033\\'

    def accept(self, room, offer):
        if self.pending:
            owner, token, deadline = self.pending
            if owner == room and offer == 'BWOffer:'+token and time.monotonic() < deadline:
                self.pending = (room, token, time.monotonic()+30)
                return '\033]7501;BWAccept=' + token + '\033\\'
        return ''

    def receive(self, room, frame):
        pending, self.pending = self.pending, None
        if not pending or pending[0] != room or time.monotonic() > pending[2]:
            raise ValueError('Expired image request')
        header = 'BWImage:' + pending[1] + ':'
        if not frame.startswith(header) or len(frame) > len(header)+4000000:
            raise ValueError('Unexpected image')
        encoded = frame[len(header):]
        raw = base64.b64decode(encoded, validate=True)
        if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('Not a PNG or over 3 MB')
        offset = 8
        data = False
        while offset+12 <= len(raw):
            size, kind = struct.unpack_from('>I4s', raw, offset)
            end = offset+8+size
            if end+4 > len(raw) or zlib.crc32(raw[offset+4:end]) != int.from_bytes(raw[end:end+4],'big'):
                raise ValueError('Damaged PNG')
            if offset == 8:
                if size != 13 or kind != b'IHDR':
                    raise ValueError('Missing PNG header')
                width, height = struct.unpack_from('>II', raw, offset+8)
                if not 0 < width*height <= 20000000:
                    raise ValueError('Invalid PNG dimensions')
            offset = end+4
            data |= kind == b'IDAT' and size > 0
            if kind == b'IEND' and size == 0 and data and offset == len(raw):
                break
        else:
            raise ValueError('Incomplete PNG')
        items = self.by_room.setdefault(room, [])
        if len(items) >= 4 or sum(len(i['content']) for i in items)+len(encoded)>4000000:
            raise ValueError('Limit: 4 images, 3 MB total')
        items.append(dict(type='image', mimeType='image/png', origin='paste',
                          fileName=f'image-{len(items)+1}.png', content=encoded))
        return f'Added {width}×{height} · ^Y remove last'
