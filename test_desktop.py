import sys
import threading
import unittest
from unittest.mock import MagicMock, patch
from desktop import Command, Desktop, fast_command, hear, validate, wake_command, grid_cell
from core import validate_intent
from test_core import intent

if sys.platform == 'darwin':
    import AppKit, ApplicationServices, Quartz  # noqa: before any test swaps modules, because they can't load twice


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

    def test_greeting_before_wake_phrase_is_allowed(self):
        self.assertEqual(wake_command('Hey Assistant, open Notepad.'), 'open Notepad.')
        self.assertIsNone(wake_command('Tell the assistant to open Notepad'))

    def test_wake_phrase_as_people_say_it_and_as_it_is_misheard(self):
        for text in ['Um, assistant, undo', "I'm assistant, undo", 'thumb, assistant, undo', 'Assistance undo', 'Okay. Assistant, undo',
                     'We went home. Assistant, undo', 'Assistant, assistant, undo']:
            self.assertEqual(wake_command(text), 'undo', text)
        self.assertEqual(wake_command('Assistant. Assistant.'), '')
        for text in ['She needs some assistance with that', 'My assistant opened it', 'We met. Assistant coaches were there']:
            self.assertIsNone(wake_command(text), text)

    def test_pause_after_wake_phrase_keeps_the_command(self):
        self.assertEqual(hear('Assistant.'), ('awake', 'Assistant.'))
        self.assertEqual(hear('Open Notepad.', awake=True), ('run', 'Open Notepad.'))
        self.assertEqual(hear('Open Notepad.', awake=False), ('ignored', 'Open Notepad.'))
        self.assertEqual(hear('', awake=True), ('ignored', ''))
        self.assertEqual(hear('Assistant, copy', awake=True), ('run', 'copy'))

    def test_natural_wording_works_without_model(self):
        notepad = Command('open_app', 'notepad')
        for text, expected in {'Could you open Notepad, please?': notepad, 'OpenNote Pad.': notepad,
                               'launch the notepad': notepad, 'open note pad for me': notepad,
                               'Can you make it louder?': Command('volume_up'),
                               'please turn the volume down': Command('volume_down'),
                               'close this window': Command('close_window')}.items():
            with self.subTest(text=text):
                self.assertEqual(fast_command(text), expected)

    def test_polite_words_inside_dictation_and_searches_are_kept(self):
        self.assertEqual(fast_command('type thanks for me please'), Command('type', 'thanks for me please'))
        self.assertEqual(fast_command('please type see you now'), Command('type', 'see you now'))
        self.assertEqual(fast_command('search Google for the beatles'), Command('web_search', 'the beatles'))

    def test_approval_needs_the_exact_phrase(self):
        self.assertEqual(fast_command('confirm action'), Command('confirm_action'))
        for text in ['could you confirm action please', 'confirm the action', 'confirmaction']:
            with self.subTest(text=text):
                self.assertIsNone(fast_command(text))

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
        with self.assertRaisesRegex(ValueError, 'confirmation'):
            Desktop({}).execute(Command('close_app', 'Word'), 123)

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
                patch.object(desktop, 'foreground', return_value=123), patch.dict('sys.modules', {'pyautogui': fake}), patch('desktop.put_text', return_value=True) as typed:
            desktop.execute(Command('type', 'Hello there'), 123)
            focus.assert_called_once_with(123)
            self.assertEqual(typed.call_args.args[0], 'Hello there')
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



class MishearingTests(unittest.TestCase):
    def test_common_mishearings_of_app_names(self):
        self.assertEqual(fast_command('switch to Crow'), Command('switch_to', 'Chrome'))
        self.assertEqual(fast_command('close crew'), Command('close_app', 'Chrome'))
        self.assertEqual(fast_command('Open Spatifia'), Command('open_item', 'Spotify'))
        self.assertEqual(fast_command('switch to Crowbar'), Command('switch_to', 'Crowbar'))


class MacDesktopTests(unittest.TestCase):
    def setUp(self):
        # Never reach the real volume, Music or apps from a test.
        for name in ('volume', 'player', 'launch'):
            real = patch('mac_apps.' + name, side_effect=AssertionError(f'a test used the real mac_apps.{name}'))
            real.start()
            self.addCleanup(real.stop)

    def mac(self):
        return patch('desktop.sys.platform', 'darwin')

    def test_ways_to_shut_down(self):
        for name, phrases in {'shutdown': ['shut down', 'shut down my mac', 'turn off the computer', 'turn my mac off'], 'restart': ['restart my mac', 'reboot'],
                              'quit_assistant': ['shut yourself down', 'close leo', 'turn yourself off']}.items():
            for said in phrases:
                self.assertEqual(fast_command(said), Command(name), said)
                with self.mac(), self.assertRaises(ValueError):
                    Desktop({}).execute(Command(name))  # Never without a yes.
        for said in ['shut down notepad', 'turn off the music', 'close this app', 'turn off bluetooth']:
            self.assertNotIn(getattr(fast_command(said), 'name', ''), ('shutdown', 'restart', 'quit_assistant'), said)

    def test_leo_wakes_it(self):
        for said, command in {'Leo, open Notes.': 'open Notes.', 'Hey Leo, open Notes': 'open Notes', 'Hi Leo. Yes': 'Yes', 'Okay Leo, stop': 'stop', 'Um, Leo, undo': 'undo', 'Hey Leo.': '', 'Leo': '', 'Assistant, undo': 'undo'}.items():
            self.assertEqual(wake_command(said, 'leo'), command, said)
        for said in ['Leonardo is a famous painter', 'I met Leo today', 'Hello, how are you?', 'I need to leave now']:
            self.assertIsNone(wake_command(said, 'leo'), said)

    def test_mac_app_names_parse(self):
        self.assertEqual(fast_command('open Safari'), Command('open_app', 'safari'))
        self.assertEqual(fast_command('open TextEdit'), Command('open_app', 'notepad'))

    def test_open_app_uses_open_a_with_fixed_name(self):
        with self.mac(), patch('mac_apps.installed', return_value={'Notes': '/x/Notes.app'}), patch('mac_apps.launch') as run:
            Desktop({}).execute(Command('open_app', 'notepad'))
            run.assert_called_once()
            run.assert_called_once_with('/x/Notes.app')

    def test_unknown_mac_app_rejected_before_running_anything(self):
        with self.mac(), patch('mac_desktop.subprocess.run') as run:
            with self.assertRaisesRegex(ValueError, 'couldn’t find'):
                Desktop({}).execute(Command('open_app', 'paintshop'))
            run.assert_not_called()

    def test_mac_shortcuts_use_command_key(self):
        desktop = Desktop({})
        fake = MagicMock()
        with self.mac(), patch.object(desktop, 'focus'), patch('mac_desktop.accessibility_trusted', return_value=True), patch('mac_desktop.keys_allowed', return_value=True), \
                patch.dict('sys.modules', {'pyautogui': fake}):
            desktop.execute(Command('copy'), 123)
            fake.hotkey.assert_called_once_with('command', 'c', interval=0.05)

    def test_mac_typing_stops_if_app_changes(self):
        desktop = Desktop({})
        fake = MagicMock()
        with self.mac(), patch.object(desktop, 'focus'), patch.object(desktop, 'foreground', return_value=456), \
                patch('mac_desktop.accessibility_trusted', return_value=True), patch('mac_desktop.keys_allowed', return_value=True), patch.dict('sys.modules', {'pyautogui': fake}):
            with self.assertRaisesRegex(ValueError, 'Window changed'):
                desktop.execute(Command('type', 'Hello'), 123)
            fake.write.assert_not_called()

    def test_mac_needs_accessibility_before_typing(self):
        desktop = Desktop({})
        fake = MagicMock()
        with self.mac(), patch.object(desktop, 'focus'), patch('mac_desktop.accessibility_trusted', return_value=False), \
                patch.dict('sys.modules', {'pyautogui': fake}):
            with self.assertRaisesRegex(ValueError, 'Accessibility'):
                desktop.execute(Command('type', 'Hello'), 123)
            fake.write.assert_not_called()

    def test_mac_media_keys_need_accessibility(self):
        with self.mac(), patch('mac_desktop.accessibility_trusted', return_value=False):
            with patch.object(Desktop, 'focus'), self.assertRaisesRegex(ValueError, 'Accessibility'):
                Desktop({}).execute(Command('tab'), 123)

    def test_mac_access_to_chosen_apps_only_is_not_reported_as_done(self):
        fake = MagicMock()
        with self.mac(), patch('mac_desktop.accessibility_trusted', return_value=True), patch('mac_desktop.keys_allowed', return_value=False), \
                patch.object(Desktop, 'focus'), patch.dict('sys.modules', {'pyautogui': fake}):
            for name in ['tab', 'copy', 'enter']:
                with self.assertRaisesRegex(ValueError, 'Nothing was done'):
                    Desktop({}).execute(Command(name), 123)
        fake.hotkey.assert_not_called()
        fake.click.assert_not_called()

    def test_volume_and_music_phrases(self):
        for said, expected in {'set volume to 50': ('set_volume', '50'), 'set the volume to thirty percent': ('set_volume', '30'), 'volume 70%': ('set_volume', '70'),
                               'max volume': ('set_volume', '100'), 'turn the volume all the way up': ('set_volume', '100'), 'half volume': ('set_volume', '50'),
                               "what's the volume": ('volume_level', ''), 'unmute': ('unmute', ''), 'turn the sound back on': ('unmute', ''),
                               'mute the sound': ('mute', ''), 'turn off the sound': ('mute', ''), 'reduce the volume': ('volume_down', ''),
                               'pause apple music': ('pause_music', 'Music'), 'stop the song on apple music': ('pause_music', 'Music'),
                               'play apple music': ('resume_music', 'Music'), 'resume the music': ('resume_music', ''), 'play it again': ('resume_music', ''),
                               'pause the video': ('pause_music', 'YouTube'), 'play the video': ('resume_music', 'YouTube'), 'stop this song': ('pause_music', ''),
                               'play next song': ('next_track', ''), 'skip this song': ('next_track', ''), 'play the previous song': ('previous_track', ''),
                               'pause spotify': ('spotify_pause', ''), 'play gasoline': ('play_song', 'gasoline'),
                               'play gasoline on apple music': ('music_play', 'gasoline')}.items():
            self.assertEqual(fast_command(said), Command(*expected), said)
        for said in ['ten', '50', 'stop it', 'stop', 'mute notifications', 'play music']:
            self.assertIsNone(fast_command(said), said)
        with self.assertRaises(ValueError):
            validate(Command('set_volume', '150'))

    def test_volume_and_pausing_routed_on_a_mac(self):
        with self.mac():
            desktop = Desktop({})
            with patch('mac_apps.volume', return_value='Volume set to 40%.') as volume:
                self.assertEqual(desktop.execute(Command('set_volume', '40')), 'Volume set to 40%.')
                volume.assert_called_once_with('set_volume', 40)
            with patch('mac_apps.pause_or_resume', return_value='Paused the video.') as pause:
                self.assertEqual(desktop.execute(Command('pause_music', 'YouTube')), 'Paused the video.')
                pause.assert_called_once_with('pause_music', 'YouTube')

    def test_mac_media_and_window_actions_routed(self):
        with self.mac(), patch('mac_desktop.media_key') as media, patch('mac_desktop.window_action') as window:
            desktop = Desktop({})
            with patch('mac_desktop.keys_allowed', return_value=True):
                desktop.execute(Command('play_pause'))
            media.assert_called_once_with('play_pause')
            with patch('mac_desktop.keys_allowed', return_value=False), patch('mac_apps.player', return_value='Now playing X.') as player:
                self.assertEqual(desktop.execute(Command('next_track')), 'Now playing X.')
                player.assert_called_once_with('next_track')
            with patch('mac_apps.volume') as volume:
                desktop.execute(Command('volume_up'))
                volume.assert_called_once_with('volume_up')
            media.assert_called_once()
            with patch.object(desktop, 'focus'), patch('mac_window.allowed'):
                desktop.execute(Command('snap_left'), 123)
            window.assert_called_once_with('snap_left', 123)

    def test_mac_shutdown_is_the_normal_unforced_request(self):
        with self.mac(), patch('mac_desktop.subprocess.run') as run:
            run.return_value.returncode = 0
            Desktop({}).execute(Command('shutdown'), confirmed=True)
            self.assertEqual(run.call_args.args[0], ['osascript', '-e', 'tell application "loginwindow" to «event aevtrsdn»'])
        with self.mac(), self.assertRaisesRegex(ValueError, 'confirmation'):
            Desktop({}).execute(Command('restart'))


if __name__ == '__main__':
    unittest.main()
