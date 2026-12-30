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
        self.frames=[]
        def capture():
            self.frames.append([a.args[:3] for a in screen.addnstr.call_args_list
                                if 4<=a.args[0]<24 and a.args[1]>=36])
            screen.addnstr.reset_mock()
        screen.refresh.side_effect=capture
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

    def test_wheel(self):
        self.play(list('/help\n'*6)+[c.KEY_MOUSE]*3,
                  [(0,60,8,0,c.BUTTON4_PRESSED),(0,60,26,0,controls.WHEEL_DOWN),
                   (0,60,8,0,controls.WHEEL_DOWN)])
        bottom,up,draft,down=self.frames[-4:]
        self.assertNotEqual(bottom,up)
        self.assertEqual(up,draft)
        self.assertEqual(bottom,down)

    def test_sgr_wheel(self):
        self.play('/help\n'*6+'\x1b[<64;61;9M\x1b[<65;61;9M')
        bottom,up,down=self.frames[-3:]
        self.assertNotEqual(bottom,up)
        self.assertEqual(bottom,down)

    def test_progress(self):
        row={'role':'assistant','timestamp':10,'openclawStreamFallback':{'source':'segment'},
             'content':[{'type':'thinking','text':'hidden'},{'type':'text','text':'Checking'}]}
        self.assertEqual(controls.latest_progress([row],9),'Checking')
        self.assertFalse(controls.latest_progress([row],11))
        self.assertFalse(controls.latest_progress([row,{'role':'user'}],9))
        self.assertFalse(controls.latest_progress([dict(row,display=False)],9))
        self.assertFalse(controls.latest_progress([dict(row,openclawStreamFallback={})],9))


class SidebarTests(unittest.TestCase):
    def test_marker(self):
        for selected in (True, False):
            self.assertEqual(controls.sidebar_marker(True, False, selected), ' ◌ ')
            self.assertEqual(controls.sidebar_marker(True, True, selected), '●◌ ')
        self.assertEqual(controls.sidebar_marker(False, True, False), ' ● ')
        self.assertEqual(controls.sidebar_marker(False, False, True), ' ▸ ')

    def setUp(self):
        self.row = dict(key='agent:main:test', unread=True, sessionId='abc', lastActivityAt=10)
        self.loaded = controls.read_revision(self.row)

    def request(self, bottom=True, messages=(('Old Charlie','hello'),), **changes):
        return controls.read_request(dict(self.row, **changes), 'main', self.loaded, messages, bottom)

    def test_read_patch(self):
        self.assertEqual(self.request(), dict(key=self.row['key'], agentId='main', unread=False,
                         expectedSessionId='abc', expectedMarkedUnreadAt=None))

    def test_skip_stale_or_viewer(self):
        for changes in [dict(unread=False), dict(sharingRole='viewer'), dict(lastActivityAt=11),
                        dict(markedUnreadAt=20), dict(sessionId='other')]:
            self.assertIsNone(self.request(**changes))

    def test_skip_unseen(self):
        self.assertIsNone(self.request(bottom=False))
        for messages in [[], [('Notice','error')], [('Progress','working')]]:
            self.assertIsNone(self.request(messages=messages))


class ProgressTimeline(unittest.TestCase):
    def test_turns_and_inline_results(self):
        rows = [('You','first'), ('Progress','start'), ('Progress','finish'),
                ('Old Charlie','reply'), ('You','next'), ('Progress','again')]
        notices = [(2,1,('/answer','Answered.')), (4,2,('Notice','error'))]
        view = controls.timeline(rows, notices, set(), 20)
        self.assertEqual([body for _,body,_ in view],
                         ['first','finish','Answered.','reply','error','next','again'])
        self.assertEqual(view[1], ('▸ Progress (2)','finish',1))
        opened = controls.timeline(rows, notices, {1}, 20)
        self.assertEqual(opened[1], ('▾ Progress (2)','1. start\n\n2. finish',1))
        self.assertEqual(opened[-1], view[-1])

    def test_poll_batch(self):
        def step(t):
            return dict(role='assistant', timestamp=t, phase='commentary',
                        content=[dict(type='thinking',text='private'),dict(type='text',text=str(t))])
        rows = [step(1),dict(role='user'),step(2),dict(step(3),display=False),step(4)]
        self.assertEqual(controls.progress_updates(rows,1), [(2,'2'),(4,'4')])

    def test_toggle_controls(self):
        play = Controls()
        timeline = controls.timeline
        def sample(rows, notices, expanded, limit):
            return timeline([('Progress','one'),('Progress','two')], notices, expanded, limit)
        with patch.object(controls,'timeline',sample):
            play.play(['\x12',' ',c.KEY_MOUSE],[(0,38,4,0,c.BUTTON1_CLICKED)])
        # The demo harness captures bubble contents, not the left border/title.
        bodies = [[text for _,_,text in frame] for frame in play.frames]
        self.assertEqual(bodies, [['two'], ['two'], ['1. one','2. two'], ['two']])
