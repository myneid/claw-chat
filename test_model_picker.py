import curses as c
import unittest
from unittest.mock import Mock, patch
import model_picker as picker


class ModelControls(unittest.TestCase):
    def choose(self, keys):
        screen = Mock()
        screen.getmaxyx.return_value = (8, 60)
        screen.get_wch.side_effect = keys
        return picker.choose(screen, list('abcdef'), 'a')

    def test_session_catalog(self):
        row = {'provider': 'mlx', 'id': '/Volumes/model'}
        with patch.object(picker, 'rpc', return_value={'models': [row, row]}) as call:
            self.assertEqual(picker.available_models('chat-1'), ['mlx//Volumes/model'])
            call.assert_called_once_with('models.list', {'sessionKey': 'chat-1'})

    def test_active_model_precedes_configured(self):
        row = dict(activeModel='fallback', activeModelProvider='local', model='primary')
        self.assertEqual(picker.current_model(row), 'local/fallback')

    def test_click_after_scroll(self):
        with patch.object(c, 'getmouse', return_value=(0, 20, 5, 0, c.BUTTON1_CLICKED)):
            self.assertEqual(self.choose([c.KEY_NPAGE, c.KEY_MOUSE]), 'e')

    def test_cancel(self):
        self.assertIsNone(self.choose(['\x1b', c.error()]))

    def test_keyboard(self):
        self.assertEqual(self.choose([c.KEY_DOWN, '\n']), 'b')
