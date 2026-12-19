import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from core import TaskStore, validate_intent, resolve_due, run_action, parse_command, quick_reminder


def intent(**kwargs):
    return dict(action='add_task', title='Maths homework', date='', time='17:00',
                delay_minutes=0, query='', folder='', message='') | kwargs


class CoreTests(unittest.TestCase):
    def test_clock_time_today(self):
        self.assertEqual(resolve_due(intent(), datetime(2026, 12, 3, 10)), datetime(2026, 12, 3, 17))

    def test_passed_bare_time_rolls_to_tomorrow(self):
        self.assertEqual(resolve_due(intent(), datetime(2026, 12, 3, 18)), datetime(2026, 12, 4, 17))

    def test_explicit_past_rejected(self):
        with self.assertRaises(ValueError):
            resolve_due(intent(date='2026-12-03'), datetime(2026, 12, 3, 18))

    def test_relative_delay_crosses_midnight(self):
        self.assertEqual(resolve_due(intent(time='', delay_minutes=2), datetime(2026, 12, 3, 23, 59)),
                         datetime(2026, 12, 4, 0, 1))

    def test_simple_delays_do_not_need_the_model(self):
        for text, title, minutes in [('Remind me to stretch in 1 minute.', 'stretch', 1),
                                     ('remind me to call mum in an hour', 'call mum', 60),
                                     ('in twenty minutes, remind me to check the oven', 'check the oven', 20),
                                     ('could you remind me in half an hour to drink water please', 'drink water', 30)]:
            with self.subTest(text=text):
                found = quick_reminder(text)
                self.assertEqual((found['title'], found['delay_minutes']), (title, minutes))
        for text in ['remind me to stretch', 'remind me to study at 5 pm', 'remind me to rest in 0 minutes', 'open Notepad']:
            with self.subTest(text=text):
                self.assertIsNone(quick_reminder(text))

    def test_missing_time_rejected(self):
        with self.assertRaises(ValueError):
            resolve_due(intent(time=''))

    def test_mixed_relative_and_absolute_rejected(self):
        with self.assertRaises(ValueError):
            resolve_due(intent(delay_minutes=2))

    def test_invalid_schema_and_commands_rejected(self):
        for value in [intent(action='shell'), intent(extra='rm'), intent(delay_minutes=True),
                      intent(action='open_folder', folder='../../'), intent(title='')]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_intent(value)

    def test_persistence_overdue_and_no_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'tasks.sqlite3'
            now = datetime.now()
            store = TaskStore(path)
            task_id = store.add("Student's homework", now - timedelta(minutes=1))
            store.add('Later', now + timedelta(hours=1))
            store.db.close()
            reopened = TaskStore(path)
            self.assertEqual([t['id'] for t in reopened.due(now)], [task_id])
            reopened.mark(task_id, 'notified')
            self.assertEqual(reopened.due(now), [])
            reopened.db.close()

    def test_cancelled_reminder_does_not_fire(self):
        store = TaskStore(':memory:')
        task_id = store.add('Cancelled', datetime.now() - timedelta(seconds=1))
        store.mark(task_id, 'cancelled')
        self.assertEqual(store.due(), [])
        store.db.close()

    def test_youtube_disabled_without_network(self):
        with patch('core.webbrowser.open') as browser:
            result = run_action(intent(action='play_youtube', query='study music'), {})
            self.assertIn('disabled', result)
            browser.assert_not_called()

    def test_chrome_uses_fixed_arguments(self):
        with patch('core.chrome_path', return_value='/chrome'), patch('core.subprocess.Popen') as process:
            run_action(intent(action='chrome_tab'), {})
            process.assert_called_once_with(['/chrome', 'about:blank'])

    def test_remote_model_rejected(self):
        with patch('core.ollama_api', return_value={'remote_host': 'remote.example'}):
            with self.assertRaises(ValueError):
                parse_command('hello', 'model-alias')


if __name__ == '__main__':
    unittest.main()
