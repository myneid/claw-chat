import curses as c
import runpy
import unittest
from unittest.mock import Mock, patch

import chat_controls as controls


class Controls(unittest.TestCase):
    def play(self, keys, mouse=()):
        with patch('sys.argv',['claw-chat','--demo','--quiet']):
            app=runpy.run_path('claw-chat')
        screen=Mock()
        screen.getmaxyx.return_value=(30,100)
        screen.get_wch.side_effect=[*keys,'\x18']
        with patch.multiple(c,raw=Mock(),use_default_colors=Mock(),init_pair=Mock(),
                            color_pair=Mock(return_value=0),mousemask=Mock(),
                            getmouse=Mock(side_effect=mouse)), \
             patch('os.environ',{}), patch('chat_controls.copy',return_value=False) as copy, \
             patch('threading.Thread') as thread:
            app['main'](screen)
        thread.assert_not_called()
        return [call.args[0] for call in copy.call_args_list]

    def test_edit_and_paste(self):
        self.assertEqual(self.play('bad\x15ab\x01Z\x05!\x0b\x16\x0b'),['Zab!','Zab!'])

    def test_bracketed(self):
        self.assertEqual(self.play('ab\x01\x1b[200~α\r\nxyz\x18\x1b[201~\x0b'),['α\nxyzab'])

    def test_keyboard(self):
        result=self.play(['/','h','e','l','p','\n','\x12',c.KEY_UP,'\x03'])
        self.assertTrue(result[0].startswith('Offline playground.'))

    def test_mouse(self):
        clicks=[(0,x,y,0,c.BUTTON1_CLICKED) for x,y in [(38,5),(36,25),(45,29)]]
        result=self.play([c.KEY_MOUSE]*3+['\x0b'],clicks)
        self.assertEqual(len(result),2)
        self.assertEqual(result[0],result[1])

    def test_progress(self):
        row={'role':'assistant','timestamp':10,'openclawStreamFallback':{'source':'segment'},
             'content':[{'type':'thinking','text':'hidden'},{'type':'text','text':'Checking'}]}
        self.assertEqual(controls.latest_progress([row],9),'Checking')
        self.assertFalse(controls.latest_progress([row],11))
        self.assertFalse(controls.latest_progress([row,{'role':'user'}],9))
        self.assertFalse(controls.latest_progress([dict(row,display=False)],9))
        self.assertFalse(controls.latest_progress([dict(row,openclawStreamFallback={})],9))
