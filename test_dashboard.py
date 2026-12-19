"""Checks for the dashboard's wording and voice meter. No window, microphone or sound."""
import threading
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
        def fail(stop_event, status):
            voice.level = 0.5
            raise RuntimeError('Microphone unplugged')
        with patch.object(voice, '_record', side_effect=fail), self.assertRaises(RuntimeError):
            voice.record(threading.Event())
        self.assertEqual(voice.level, 0.0)


if __name__ == '__main__':
    unittest.main()
