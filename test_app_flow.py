"""Headless event-flow checks; no GUI window, microphone, or OS input is created."""
import threading
import time
import unittest
from unittest.mock import MagicMock, patch
from app import Assistant
from desktop import Command


def fake_app():
    app = Assistant.__new__(Assistant)
    app.action_cancel = threading.Event()
    app.pending = None
    app.pending_action = None
    app.preview = MagicMock()
    app.confirm = MagicMock()
    app.say = MagicMock()
    app.report = MagicMock()
    app.finish = MagicMock()
    app.desktop = MagicMock()
    app.desktop.title.return_value = 'Notepad'
    app.hide_grid = MagicMock()
    app.execute_control = MagicMock()
    app.grid_window = None
    return app


class FlowTests(unittest.TestCase):
    def test_close_is_staged_and_confirmation_consumed_once(self):
        app = fake_app()
        app.handle_control(Command('close_window'), 123)
        app.execute_control.assert_not_called()
        self.assertEqual(app.pending_action[:2], (Command('close_window'), 123))
        app.handle_control(Command('confirm_action'), 123)
        app.execute_control.assert_called_once_with(Command('close_window'), 123, confirmed=True)
        self.assertIsNone(app.pending_action)
        app.handle_control(Command('confirm_action'), 123)
        self.assertEqual(app.execute_control.call_count, 1)

    def test_expired_confirmation_does_not_execute(self):
        app = fake_app()
        app.pending_action = (Command('shutdown'), 123, time.monotonic() - 1)
        app.handle_control(Command('confirm_action'), 123)
        app.execute_control.assert_not_called()

    def test_cancel_discards_pending_task_and_action(self):
        app = fake_app()
        app.pending = ('task', object())
        app.pending_action = (Command('close_window'), 123, time.monotonic() + 45)
        app.handle_control(Command('cancel_action'), 123)
        self.assertIsNone(app.pending)
        self.assertIsNone(app.pending_action)

    def test_voice_save_uses_existing_pending_reminder(self):
        app = fake_app()
        app.pending = ('task', object())
        app.save_task = MagicMock()
        app.handle_control(Command('save_reminder'), 123)
        app.save_task.assert_called_once()
        app.finish.assert_called_once()

    def test_stopped_request_does_not_execute_delayed_model_output(self):
        app = fake_app()
        app.action_cancel.set()
        app.handle_control(Command('enter'), 123)
        app.execute_control.assert_not_called()
        app.finish.assert_called_once()


if __name__ == '__main__':
    unittest.main()
