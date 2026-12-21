"""Checks for the dashboard's wording and voice meter. No window, microphone or sound."""
import threading
import time
import unittest
from unittest.mock import patch
from dashboard import action_question, plain_error, Dashboard
from desktop import Command, CONFIRM_ACTIONS
from theme import meter_height
from voice import Voice


class WordingTests(unittest.TestCase):
    def test_ollama_connection_error_says_what_to_do(self):
        text = plain_error('URLError: <urlopen error [WinError 10061] refused>')
        self.assertIn('Open Ollama', text)
        self.assertNotIn('WinError', text)

    def test_error_type_is_hidden_but_message_is_kept(self):
        self.assertEqual(plain_error('ValueError: Say show grid first.'), 'Say show grid first.')
        self.assertEqual(plain_error('Done: copy'), 'Done: copy')

    def test_every_risky_action_has_its_own_question(self):
        questions = {action_question(Command(name), 'Notepad')[0] for name in CONFIRM_ACTIONS}
        self.assertEqual(len(questions), len(CONFIRM_ACTIONS))
        self.assertEqual(action_question(Command('close_window'), 'Notepad'), ('Close this window?', 'Notepad'))
        self.assertIn('Save your work', action_question(Command('shutdown'), '')[1])

    def test_long_phrases_fold_without_losing_words(self):
        phrase = 'Play relaxing piano music on YouTube'
        self.assertEqual(Dashboard.fold(phrase).replace('\n', ' '), phrase)
        self.assertEqual(Dashboard.fold('Copy'), 'Copy')


class MeterTests(unittest.TestCase):
    def test_height_stays_in_range_and_rises_with_loudness(self):
        heights = [meter_height(level) for level in [0, 0.001, 0.012, 0.1, 1, 5]]
        self.assertEqual(heights, sorted(heights))
        self.assertEqual((heights[0], heights[-1]), (0.0, 1.0))

    def test_level_returns_to_zero_when_recording_fails(self):
        voice = Voice({}, threading.Lock())
        def fail(*args):
            voice.level = 0.5
            raise RuntimeError('Microphone unplugged')
        with patch.object(voice, '_record', side_effect=fail), self.assertRaises(RuntimeError):
            voice.record(threading.Event())
        self.assertEqual(voice.level, 0.0)


class PillTests(unittest.TestCase):
    def look(self, outcome=None, **state):
        from types import SimpleNamespace
        from dashboard import Dashboard
        board = Dashboard.__new__(Dashboard)
        values = dict(voice_stop=threading.Event(), pending_action=None, awake=False, writing=False, busy=False, speaking=threading.Event(),
                      voice=SimpleNamespace(model=1), config={}, offer='', offer_time=0) | state
        board.app, board.outcome = SimpleNamespace(**values), outcome
        board.last_heard, board.ask_title = SimpleNamespace(get=lambda: 'open notes'), SimpleNamespace(get=lambda: 'Delete the note?')
        return board.pill_state()

    def test_pill_says_what_is_happening(self):
        off = threading.Event()
        off.set()
        now = time.monotonic()
        for state, look in [({}, 'waiting'), ({'awake': True}, 'awake'), ({'busy': True}, 'working'), ({'writing': True, 'busy': True}, 'working'),
                            ({'pending_action': (1,)}, 'asking'), ({'voice_stop': off}, 'off'), ({'outcome': ('error', 'No', now)}, 'error'),
                            ({'outcome': ('done', 'Yes', now - 60)}, 'waiting')]:
            self.assertEqual(self.look(**state)[0], look, state)
        self.assertEqual(self.look(busy=True)[1], 'Open notes')


if __name__ == '__main__':
    unittest.main()
