"""Reaching apps, files and windows by name. Uses a temporary folder; opens nothing for real."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import computer
from core import validate_intent
from desktop import Command, Desktop, fast_command
from test_core import intent


class PhraseTests(unittest.TestCase):
    def test_names_become_the_right_kind_of_command(self):
        for text, expected in {
                'Open VLC media player.': Command('open_item', 'VLC media player'),
                'could you open my biology notes please': Command('open_item', 'biology notes'),
                'open file science report': Command('open_file', 'science report'),
                'open the holiday photos folder': Command('open_folder', 'holiday photos'),
                'find my maths homework': Command('find_item', 'maths homework'),
                'switch to Word': Command('switch_to', 'Word'),
                'close Chrome': Command('close_app', 'Chrome'),
                'open Bluetooth settings': Command('settings_page', 'Bluetooth'),
                'open settings': Command('settings_page', ''),
                'close settings': Command('close_app', 'settings'),
                'switch to settings': Command('switch_to', 'settings'),
                'make it brighter': Command('brightness_up'),
                'take a screenshot': Command('screenshot'),
                'open wikipedia.org': Command('website', 'wikipedia.org'),
                'open report.pdf': Command('open_item', 'report.pdf')}.items():
            with self.subTest(text=text):
                self.assertEqual(fast_command(text), expected)

    def test_earlier_commands_keep_their_meaning(self):
        for text, expected in {'close tab': Command('close_tab'), 'close the window': Command('close_window'),
                               'switch window': Command('switch_window'), 'open YouTube': Command('open_youtube'),
                               'open Notepad': Command('open_app', 'notepad'), 'go back': Command('back')}.items():
            with self.subTest(text=text):
                self.assertEqual(fast_command(text), expected)

    def test_two_requests_in_one_are_left_to_the_model(self):
        self.assertIsNone(fast_command('open Chrome and search for cats'))

    def test_model_may_name_things_but_not_paths_to_run(self):
        validate_intent(intent(action='desktop', query='open_item', title='biology notes'))
        with self.assertRaises(ValueError):
            validate_intent(intent(action='desktop', query='run_command', title='format c'))


class MatchingTests(unittest.TestCase):
    def test_closeness_order(self):
        scores = [computer.closeness('maths homework', name) for name in
                  ['Maths_Homework', 'MathsHomework-2', 'Grade 4 maths homework', 'Math homewrk', 'Holiday']]
        self.assertEqual(scores, [4, 3, 2, 1, 0])

    def test_short_words_do_not_match_inside_others(self):
        self.assertEqual(computer.closeness('art', 'Cartoon'), 0)

    def test_app_is_found_without_its_makers_name(self):
        apps = computer.Apps()
        apps.found = {'Google Chrome': 'c', 'Chrome Remote Desktop': 'r', 'Adobe Photoshop 2026': 'p', 'WhatsApp': 'w'}
        self.assertEqual(apps.match('chrome')[:2], (4, 'Google Chrome'))
        self.assertEqual(apps.match('photoshop')[1], 'Adobe Photoshop 2026')
        self.assertEqual(apps.match("what's app")[1], 'WhatsApp')
        self.assertEqual(apps.match('spotify')[0], 0)

    def test_only_the_named_app_is_closed(self):
        windows = [(1, 'How to use Notepad - Google Chrome', 'chrome'), (2, 'Untitled - Notepad', 'notepad'), (3, 'Report - Word', 'word')]
        self.assertEqual([w[0] for w in computer.app_windows('notepad', windows)], [2])
        self.assertEqual([w[0] for w in computer.app_windows('google chrome', windows)], [1])
        self.assertEqual(computer.app_windows('spotify', windows), [])


class CloseTests(unittest.TestCase):
    WINDOWS = [(1, 'News - Google Chrome', 'chrome'), (2, 'Untitled - Notepad', 'notepad'), (3, 'Calculator', 'Calculator'),
               (4, 'Biology notes - Word', 'word'), (5, 'Old list - Notepad', 'notepad'), (6, 'app.py - Visual Studio Code', 'visual studio code')]

    def handles(self, asked, opened=(), front=0):
        with patch('computer.open_windows', return_value=self.WINDOWS):
            return [w[0] for w in computer.prepare_close(asked, opened, front).windows]

    def test_phrases_reach_closing(self):
        for text, value in {'close all apps': 'all apps', 'close it': 'it', 'shut notepad': 'notepad', 'close this app': 'this app',
                            'close notepad and close calculator': 'notepad and calculator', 'exit the calculator app': 'calculator',
                            'close the apps that have been opened': 'apps that have been opened', 'shut down notepad': 'notepad'}.items():
            with self.subTest(text=text):
                self.assertEqual(fast_command(text), Command('close_app', value))
        for text in ['shut down', 'shut down the laptop', 'close notepad and open chrome']:
            with self.subTest(text=text):
                found = fast_command(text)
                self.assertTrue(found is None or found.name == 'shutdown', found)

    def test_which_windows_are_meant(self):
        for asked, expected in {'calculator': [3], 'notepad': [2, 5], 'notepad and calculator': [2, 5, 3], 'calculator, word and chrome': [3, 4, 1],
                                'biology notes': [4], 'vs code': [6], 'all apps': [1, 2, 3, 4, 5, 6], 'everything': [1, 2, 3, 4, 5, 6],
                                'apps that have been opened': [1, 2, 3, 4, 5, 6], 'all open apps': [1, 2, 3, 4, 5, 6],
                                'all apps except chrome and vs code': [2, 3, 4, 5]}.items():
            with self.subTest(asked=asked):
                self.assertEqual(self.handles(asked), expected)

    def test_last_opened_and_front(self):
        opened = [('calculator', {1, 2, 4, 5, 6}), ('notepad', {1, 3, 4, 5, 6})]
        self.assertEqual(self.handles('it', opened, 1), [2])
        self.assertEqual(self.handles('this', opened, 1), [1])
        self.assertEqual(self.handles('it', [], 4), [4])
        self.assertEqual(self.handles('apps you opened', opened), [3, 2])  # Not the Notepad that was already open.

    def test_refusals_close_nothing(self):
        for asked, message in {'spotify': 'isn’t open', 'apps you opened': 'Nothing I opened', 'it': 'Say which app',
                               'all apps except spotify': 'not sure what to keep', 'chrome except chrome': 'leaves nothing'}.items():
            with self.subTest(asked=asked), self.assertRaisesRegex(ValueError, message):
                self.handles(asked)

    def test_question_lists_what_will_close(self):
        with patch('computer.open_windows', return_value=self.WINDOWS):
            self.assertEqual(computer.prepare_close('notepad and calculator').question, 'Close Notepad and Calculator?')
            everything = computer.prepare_close('all apps')
            self.assertEqual(everything.question, 'Close 5 apps?')
            self.assertIn('Chrome, Notepad, Calculator, Word', everything.detail)
            self.assertIn('spotify isn’t open', computer.prepare_close('notepad and spotify').detail)

    def test_closing_needs_confirmation(self):
        change = computer.CloseApps(tuple(self.WINDOWS[:1]))
        with self.assertRaisesRegex(ValueError, 'confirmation'):
            Desktop({}).execute(change, 0)
        with patch('desktop.sys.platform', 'win32'), self.assertRaisesRegex(ValueError, 'shown to you'):
            Desktop({}).execute(Command('close_app', 'chrome'), 0, True)

    def test_app_that_stays_open_is_reported(self):
        change = computer.CloseApps((self.WINDOWS[1], self.WINDOWS[2]))
        with patch('computer.open_windows', side_effect=[self.WINDOWS, [self.WINDOWS[1]]]), \
                patch('computer.ctypes.windll.user32.PostMessageW') as post:
            self.assertEqual(computer.close_windows(change, 0), 'Closed Calculator. Notepad is still open, perhaps asking you to save.')
            self.assertEqual(post.call_count, 2)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ['Biology Notes.docx', 'School/Science report.pdf', 'School/Science report final.pdf', 'Old/Biology Notes.docx',
                     'setup helper.bat', 'AppData/hidden thing.txt']:
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text('x')
        os.utime(self.root / 'Old/Biology Notes.docx', (1, 1))
        self.started, self.shown = [], []
        for target, replacement in [('os.startfile', self.started.append), ('computer.show_in_folder', self.shown.append),
                                    ('computer.drives', lambda: []), ('computer.Path.home', lambda: self.root)]:
            patcher = patch(target, replacement, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def open(self, asked, kind='file'):
        return computer.open_anything(asked, kind, lambda title: self.root)

    def test_newest_of_two_same_names_opens(self):
        self.assertIn('Biology Notes', self.open('biology notes'))
        self.assertEqual(self.started, [str(self.root / 'Biology Notes.docx')])

    def test_exact_name_beats_longer_name(self):
        self.open('science report')
        self.assertEqual(self.started, [str(self.root / 'School' / 'Science report.pdf')])

    def test_unclear_name_asks_instead_of_guessing(self):
        with self.assertRaisesRegex(ValueError, 'Say more of the name'):
            self.open('science')
        self.assertEqual(self.started, [])

    def test_scripts_are_shown_not_run(self):
        self.assertIn('instead of running', self.open('setup helper'))
        self.assertEqual((self.started, len(self.shown)), ([], 1))

    def test_system_folders_are_searched_last(self):
        self.open('hidden thing')
        self.assertEqual(len(self.started), 1)

    def test_missing_and_cancelled(self):
        with self.assertRaisesRegex(ValueError, 'couldn’t find'):
            self.open('zebra crossing')
        stop = threading.Event()
        stop.set()
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            computer.search('biology', cancel=stop)

    def test_own_applications_from_settings_still_win(self):
        desktop = Desktop({'applications': {'obs': 'C:/obs64.exe'}})
        with patch.object(desktop, 'open_app', return_value='Opening obs.') as opened:
            desktop.use_computer('open_item', 'OBS')
            opened.assert_called_once_with('obs')


if __name__ == '__main__':
    unittest.main()
