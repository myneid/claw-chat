import runpy, os, base64
import subprocess
import unittest
from unittest.mock import patch


class BlinkBellTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'TERM_PROGRAM':'test','TMUX':'','KITTY_WINDOW_ID':''})
        env.start()
        self.addCleanup(env.stop)

    def test_previews(self):
        with patch('sys.argv',['claw-chat']), patch.dict(os.environ,TERM_PROGRAM='Wink'):
            chat=runpy.run_path('claw-chat')
            with patch('sys.stdout') as out:
                chat['alert_reply']('💻'*55,'Hello\n\x1b\a'+('é'*200))
            packet=out.write.call_args.args[0]
            self.assertTrue(packet.startswith('\x1b]7501;state=done:app=ClawChat:id=clawchat:'))
            self.assertTrue(packet.endswith('\x1b\\'))
            title,msg=packet[:-2].split('title=')[1].split(':msg=')
            self.assertLessEqual(len(base64.b64decode(title)),192)
            message=base64.b64decode(msg).decode()
            self.assertEqual(len(message),120)
            self.assertTrue(message.startswith('Hello é'))
            self.assertTrue(message.endswith('…'))

    def test_private_in_wink(self):
        with patch.dict(os.environ,TERM_PROGRAM='Wink'):
            run,out=self.alert('--private-alerts')
            out.write.assert_called_once_with('\a')
            run.assert_not_called()

    def test_tmux(self):
        with patch('sys.argv',['claw-chat']), patch.dict(os.environ,TERM_PROGRAM='Wink',TMUX='yes',TMUX_PANE='%7'):
            chat=runpy.run_path('claw-chat')
            with patch('subprocess.check_output',return_value='42 all 0 0 1'),patch('sys.stdout') as out:
                chat['alert_reply']('title','message')
                packet=out.write.call_args.args[0]
                self.assertTrue(packet.startswith('\x1bPtmux;\x1b\x1b]7501;'))
                self.assertIn('id=clawchat/42/7:',packet)
            with patch('subprocess.check_output',return_value='42 on 0 0 1'),patch('sys.stdout') as out:
                chat['alert_reply']('title','message')
                out.write.assert_called_once_with('\a')

    def alert(self, *flags, failure=None):
        with patch('sys.argv', ['claw-chat', *flags]):
            chat = runpy.run_path('claw-chat')
        with patch('threading.Thread') as thread, patch('subprocess.run', side_effect=failure) as run, patch('sys.stdout') as out:
            thread.side_effect = lambda target, daemon, args=(): type('Worker', (), {'start': lambda self: target(*args)})()
            chat['alert_reply']()
            return run, out

    @patch('sys.platform', 'darwin')
    def test_default_mac_bell(self):
        run, out = self.alert()
        run.assert_not_called()
        out.write.assert_called_once_with('\a')

    @patch('sys.platform', 'darwin')
    def test_consecutive_replies(self):
        with patch('sys.argv',['claw-chat']):
            chat=runpy.run_path('claw-chat')
        with patch('sys.stdout') as out, patch('subprocess.run') as run:
            for _ in range(3):
                chat['alert_reply']()
            self.assertEqual([c.args for c in out.write.call_args_list], [('\a',)] * 3)
            self.assertEqual(out.flush.call_count, 3)
            run.assert_not_called()

    def test_generic(self):
        run, out = self.alert('--blink-bell', '--private-alerts')
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ['ring','-title','Claw Chat','-state','attention','New reply'])
        out.write.assert_not_called()

    def test_no_push(self):
        for flags in [('--blink-bell','--quiet'), ('--blink-bell','--demo','--private-alerts'), ('--private-alerts',)]:
            run, out = self.alert(*flags)
            run.assert_not_called()
            if '--quiet' in flags:
                out.write.assert_not_called()

    def test_failure(self):
        for exc in [FileNotFoundError(), subprocess.TimeoutExpired('ring',10), subprocess.CalledProcessError(1,'ring')]:
            run, out = self.alert('--blink-bell', failure=exc)
            out.write.assert_called_once_with('\a')


class CompletionTests(unittest.TestCase):
    def test_only_once_after_idle(self):
        from chat_controls import completed_replies
        previous = {'a': 'prior'}
        def poll(text, **state):
            row = dict(key='a', lastAssistantMessage=text, **state)
            return list(completed_replies([row], previous))
        self.assertFalse(poll('progress', hasActiveRun=True))
        self.assertFalse(poll('more', status='running'))
        self.assertFalse(poll('final', activeRunIds=['run']))
        self.assertEqual([r['lastAssistantMessage'] for r in poll('final')], ['final'])
        self.assertFalse(poll('final'))
        self.assertEqual(len(poll('quick reply')), 1)

class PaneReaderTests(unittest.TestCase):
    def packet(self, info, *flags):
        with patch.dict(os.environ, TERM_PROGRAM='tmux', TMUX='socket', TMUX_PANE='%7'), \
             patch('sys.argv', ['claw-chat', *flags]), patch('sys.stdout') as out, \
             patch('subprocess.check_output', return_value=info), patch('subprocess.run') as run:
            runpy.run_path('claw-chat')['alert_reply']('Room','Hello π')
            run.assert_not_called()
            return [c.args[0] for c in out.write.call_args_list]

    def test_raw_osc_in_hidden_or_detached_pane(self):
        for flags in [(), ('--blink-bell',)]:
            self.assertEqual(self.packet('42 1 on', *flags),
                ['\033]7501;state=done:app=ClawChat:id=clawchat/42/7:title=Um9vbQ==:msg=SGVsbG8gz4A=\033\\'])

    def test_opt_in_and_privacy(self):
        for info in ['42 0 on', '42 1 off', '42 1']:
            self.assertEqual(self.packet(info), ['\a'])
        for flag in ['--private-alerts', '--demo']:
            self.assertEqual(self.packet('42 1 on', flag), ['\a'])
        self.assertEqual(self.packet('42 1 on','--quiet'), [])
