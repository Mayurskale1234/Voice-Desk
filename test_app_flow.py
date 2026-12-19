"""Headless event-flow checks; no GUI window, microphone, or OS input is created."""
import queue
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
    app.agent = None
    app.draft = ''
    app.dashboard = MagicMock()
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


    def run_handsfree(self, utterances):
        """Run the real loop on made-up recordings: (seconds of audio or None, words heard)."""
        app = fake_app()
        app.stop, app.voice_stop, app.cycle_done = threading.Event(), threading.Event(), MagicMock()
        app.speaking, app.speech, app.events = threading.Event(), queue.Queue(), queue.Queue()
        app.busy, app.awake, app.config = False, False, {}
        app.target = lambda: 123
        app.voice = MagicMock()
        steps, checked = iter(utterances), []
        current = {}
        def record(stop_event, status=None):
            step = next(steps, None)
            if step is None:
                stop_event.set()
                return None
            current['words'] = step[1]
            return None if step[0] is None else [0.0] * int(step[0] * 16000)
        def transcribe(audio):
            checked.append(len(audio) / 16000)
            return current['words']
        app.voice.record.side_effect, app.voice.transcribe.side_effect = record, transcribe
        app.handsfree_loop(app.voice_stop)
        events = [app.events.get_nowait() for _ in range(app.events.qsize())]
        return [(kind, value[0] if kind == 'heard' else None) for kind, value in events
                if kind in ['heard', 'awake', 'asleep', 'voice_error']], checked

    def test_other_speech_is_dropped_after_the_opening(self):
        events, checked = self.run_handsfree([(9, 'and then we went to the shop'), (4, 'open Notepad')])
        self.assertEqual(events, [])
        self.assertEqual(checked, [2.5, 2.5])

    def test_wake_phrase_and_command_in_one_breath(self):
        events, checked = self.run_handsfree([(4, 'Assistant, open Notepad')])
        self.assertEqual(events, [('heard', 'open Notepad')])
        self.assertEqual(checked, [2.5, 4])

    def test_wake_phrase_then_pause_takes_only_the_next_words(self):
        events, _ = self.run_handsfree([(1, 'Assistant.'), (1, 'copy'), (1, 'paste')])
        self.assertEqual(events, [('awake', None), ('heard', 'copy')])

    def test_goes_back_to_waiting_when_no_command_follows(self):
        events, _ = self.run_handsfree([(1, 'Assistant.'), (None, ''), (1, 'open Notepad')])
        self.assertEqual(events, [('awake', None), ('asleep', None)])


if __name__ == '__main__':
    unittest.main()
