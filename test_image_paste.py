import base64
from pathlib import Path
import unittest
from image_paste import DraftImages

class PasteTests(unittest.TestCase):
    def test_one_use(self):
        p=DraftImages()
        p.request(1)
        image=base64.b64encode(Path(__file__).with_name('preview.png').read_bytes()).decode()
        frame='BWImage:'+p.pending[1]+':'+image
        p.receive(1,frame)
        self.assertEqual(p.by_room[1][0]['content'],image)
        with self.assertRaises(ValueError): p.receive(1,frame)
        p.request(1)
        with self.assertRaises(ValueError): p.receive(2,'BWImage:'+p.pending[1]+':'+image)
        self.assertNotIn(2,p.by_room)

    def test_invalid(self):
        p=DraftImages()
        for body in ['error','AAAA','A'*4000001]:
            p.request(1)
            with self.assertRaises(ValueError): p.receive(1,'BWImage:'+p.pending[1]+':'+body)
        self.assertFalse(p.by_room)

    def test_only_current_request_acknowledged(self):
        p=DraftImages()
        p.request(1)
        token=p.pending[1]
        offer='BWOffer:'+token
        self.assertFalse(p.accept(2,offer))
        self.assertFalse(p.accept(1,offer+'x'))
        self.assertIn('BWAccept='+token,p.accept(1,offer))
        p.pending=(1,token,0)
        self.assertFalse(p.accept(1,offer))
