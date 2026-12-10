import threading
import unittest
from unittest.mock import MagicMock, patch
from desktop import Command, Desktop, fast_command, validate, wake_command, grid_cell
from core import validate_intent
from test_core import intent


class DesktopTests(unittest.TestCase):
    def test_common_commands_parse_without_model(self):
        examples = {'Open Notepad.': Command('open_app', 'notepad'),
                    'switch window': Command('switch_window'),
                    'press enter': Command('enter'),
                    'scroll down five': Command('scroll_down', '5'),
                    'grid nine': Command('grid', '9')}
        for text, expected in examples.items():
            with self.subTest(text=text):
                self.assertEqual(fast_command(text), expected)

    def test_dictation_preserves_case_and_punctuation(self):
        self.assertEqual(fast_command('Type Hello, Eshal!'), Command('type', 'Hello, Eshal!'))

    def test_dictation_cannot_include_hidden_enter(self):
        with self.assertRaises(ValueError):
            validate(Command('type', 'hello\nsubmit'))

    def test_wake_phrase_must_start_utterance(self):
        self.assertIsNone(wake_command('someone said assistant open chrome'))
        self.assertEqual(wake_command('Assistant, open Chrome.'), 'open Chrome.')
        self.assertIsNone(wake_command('assistants open chrome'))

    def test_invalid_operations_and_domains_rejected(self):
        for cmd in [Command('shell', 'echo test'), Command('website', 'file:///C:/'),
                    Command('website', 'example.com/path'), Command('grid', '10'),
                    Command('open_app', 'cmd /c echo hello'), Command('click', 'extra')]:
            with self.subTest(cmd=cmd), self.assertRaises(ValueError):
                validate(cmd)

    def test_model_cannot_approve_or_invent_dictation(self):
        for name in ['type', 'confirm_action', 'cancel_action', 'save_reminder']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_intent(intent(action='desktop', query=name, title=''))

    def test_grid_refines_center(self):
        bounds = grid_cell((0, 0, 900, 900), '5')
        self.assertEqual(bounds, (300, 300, 600, 600))
        self.assertEqual(grid_cell(bounds, '9'), (500, 500, 600, 600))

    def test_close_needs_confirmation_before_execution(self):
        with self.assertRaisesRegex(ValueError, 'confirmation'):
            Desktop({}).execute(Command('close_window'), 123)

    def test_cancel_event_blocks_execution(self):
        event = threading.Event()
        event.set()
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            Desktop({}).execute(Command('enter'), 123, cancel_event=event)

    def test_focus_change_rejects_input(self):
        desktop = Desktop({})
        with patch.object(desktop, 'foreground', return_value=999), patch.object(desktop, 'is_ours', return_value=False):
            with self.assertRaisesRegex(ValueError, 'changed'):
                desktop.focus(123)

    def test_typing_targets_window_without_enter(self):
        desktop = Desktop({})
        fake = MagicMock()
        with patch('desktop.sys.platform', 'win32'), patch.object(desktop, 'focus') as focus, \
                patch.object(desktop, 'foreground', return_value=123), patch.dict('sys.modules', {'pyautogui': fake}):
            desktop.execute(Command('type', 'Hello there'), 123)
            focus.assert_called_once_with(123)
            fake.write.assert_called_once_with('Hello there', interval=0.02)
            fake.press.assert_not_called()

    def test_web_disabled_before_browser_request(self):
        with patch('desktop.sys.platform', 'win32'), patch('desktop.webbrowser.open') as browser:
            with self.assertRaisesRegex(ValueError, 'disabled'):
                Desktop({}).execute(Command('website', 'example.com'))
            browser.assert_not_called()

    def test_shutdown_never_uses_force_or_positive_timeout(self):
        with patch('desktop.sys.platform', 'win32'), patch('desktop.subprocess.run') as run:
            Desktop({}).execute(Command('shutdown'), confirmed=True)
            args = run.call_args.args[0]
            self.assertEqual(args[1:], ['/s', '/t', '0'])
            self.assertNotIn('/f', args)


if __name__ == '__main__':
    unittest.main()
