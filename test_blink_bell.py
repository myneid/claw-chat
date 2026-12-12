import runpy
import subprocess
import unittest
from unittest.mock import patch


class BlinkBellTests(unittest.TestCase):
    def alert(self, *flags, failure=None):
        with patch('sys.argv', ['claw-chat', *flags]):
            chat = runpy.run_path('claw-chat')
        with patch('threading.Thread') as thread, patch('subprocess.run', side_effect=failure) as run, patch('sys.stdout') as out:
            thread.side_effect = lambda target, daemon, args=(): type('Worker', (), {'start': lambda self: target(*args)})()
            chat['alert_reply']('secret name', 'secret answer')
            return run, out

    @patch('sys.platform', 'darwin')
    def test_default_mac_bell(self):
        run, out = self.alert()
        run.assert_not_called()
        out.write.assert_called_once_with('\a')

    def test_every_bell(self):
        with patch('sys.argv',['claw-chat']):
            chat=runpy.run_path('claw-chat')
        with patch('subprocess.run') as run:
            self.assertEqual(chat['bell_output'](b'ab\a\ac\a',chat['mac_alert']),b'abc')
            self.assertEqual(run.call_count,3)
            self.assertEqual(run.call_args.args[0][0],'/usr/bin/osascript')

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
