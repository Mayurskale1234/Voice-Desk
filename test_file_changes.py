"""Renaming, moving and deleting. Works only in a temporary folder; the Recycle Bin call is replaced."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import file_changes
from core import validate_intent
from desktop import Command, Desktop, fast_command
from test_app_flow import fake_app
from test_core import intent


class PhraseTests(unittest.TestCase):
    def test_phrases(self):
        for text, expected in {
                'Rename draft to final report.': Command('rename_item', 'any|draft|final report'),
                'please rename the file science notes to biology notes': Command('rename_item', 'file|science notes|biology notes'),
                'move my homework to the School folder': Command('move_item', 'any|homework|School folder'),
                'move folder photos into Documents': Command('move_item', 'folder|photos|Documents'),
                'delete the old report file': Command('delete_item', 'file|old report|'),
                'delete report in Downloads': Command('delete_item', 'any|report in Downloads|'),
                'move old report to the recycle bin': Command('delete_item', 'any|old report|')}.items():
            with self.subTest(text=text):
                self.assertEqual(fast_command(text), expected)

    def test_other_meanings_are_not_file_changes(self):
        for text in ['delete my reminder', 'move the mouse to the left', 'delete report and open Chrome', 'delete', 'rename report']:
            with self.subTest(text=text):
                self.assertIsNone(fast_command(text))
        self.assertEqual(fast_command('type delete old report'), Command('type', 'delete old report'))

    def test_the_ai_can_never_ask_for_a_file_change(self):
        for name in ['rename_item', 'move_item', 'delete_item']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_intent(intent(action='desktop', query=name, title='any|report|x'))


class ChangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(os.path.realpath(self.temp.name))
        for name in ['Documents/Draft.docx', 'Documents/Final.docx', 'Downloads/Report.pdf', 'Downloads/Deep/Report.pdf',
                     'Documents/Report.pdf', 'Documents/School/Maths.txt', 'Downloads/Maths.txt', 'Projects/a.txt', 'Projects/b.txt',
                     'Windows Notes/x.txt']:
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        self.recycled = []

        def recycle(source, destination=None):
            self.recycled.append(source)
            os.rename(source, self.home / f'binned {len(self.recycled)}')
            return True
        # The temporary folder is inside AppData, which is protected, so only that check is told to look away.
        real_check = file_changes.check_allowed
        home = self.home

        def check(path, places):
            with patch('file_changes.os.path.abspath', lambda p: p.replace(str(home), 'Z:\\home')), \
                    patch('file_changes.os.path.realpath', lambda p: p.replace(str(home), 'Z:\\home')), \
                    patch('file_changes.Path.home', lambda: Path('Z:\\home')):
                real_check(path, {k: v.replace(str(home), 'Z:\\home') for k, v in places.items()})
        for target, replacement in [('computer.drives', lambda: []), ('computer.Path.home', lambda: self.home),
                                    ('file_changes.shell_change', recycle), ('file_changes.check_allowed', check),
                                    ('file_changes.bin_room', lambda path: 10**9)]:
            patcher = patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def known(self, title):
        path = self.home / title
        if not path.is_dir():
            raise ValueError('missing')
        return path

    def prepare(self, name, value):
        return file_changes.prepare(Command(name, value), self.known)

    def refuse(self, name, value, message):
        before = sorted(str(p) for p in self.home.rglob('*'))
        with self.assertRaisesRegex(ValueError, message):
            self.prepare(name, value)
        self.assertEqual(sorted(str(p) for p in self.home.rglob('*')), before)

    def test_preparing_changes_nothing_and_applying_renames(self):
        change = self.prepare('rename_item', 'any|draft|essay')
        self.assertTrue((self.home / 'Documents/Draft.docx').exists())
        self.assertEqual(change.question, 'Rename “Draft.docx” to “essay.docx”?')
        file_changes.apply(change, self.known)
        self.assertEqual((self.home / 'Documents/essay.docx').read_text(), 'Documents/Draft.docx')

    def test_capital_letters_can_be_changed(self):
        file_changes.apply(self.prepare('rename_item', 'any|draft|DRAFT'), self.known)
        self.assertIn('DRAFT.docx', os.listdir(self.home / 'Documents'))

    def test_rename_refusals(self):
        self.refuse('rename_item', 'any|draft|final', 'already has')
        self.refuse('rename_item', 'any|draft|essay.exe', 'file type')
        self.refuse('rename_item', 'any|draft|..\\\\essay', 'can’t be used')
        self.refuse('rename_item', 'any|draft|con', 'can’t be used')

    def test_version_number_is_not_a_file_type(self):
        self.assertTrue(self.prepare('rename_item', 'any|draft|essay 1.5').target.endswith('essay 1.5.docx'))

    def test_move(self):
        file_changes.apply(self.prepare('move_item', 'any|draft|School folder'), self.known)
        self.assertTrue((self.home / 'Documents/School/Draft.docx').exists())
        self.refuse('move_item', 'any|maths in downloads|School', 'already has')
        self.refuse('move_item', 'any|final|Documents', 'already in')
        self.refuse('move_item', 'any|final|Nowhere', 'couldn’t find a folder')

    def test_delete_goes_to_the_bin(self):
        change = self.prepare('delete_item', 'folder|projects|')
        self.assertIn('2 files inside', change.detail)
        self.assertIn('Recycle Bin', file_changes.apply(change, self.known))
        self.assertEqual(self.recycled, [str(self.home / 'Projects')])

    def test_never_guesses_between_two(self):
        self.refuse('delete_item', 'any|report|', '3 things match')
        self.assertEqual(self.prepare('delete_item', 'any|report in downloads|').source, str(self.home / 'Downloads' / 'Report.pdf'))

    def test_similar_sounding_name_is_not_enough(self):
        self.refuse('delete_item', 'any|projecks|', 'couldn’t find')

    def test_deleting_needs_the_full_name(self):
        self.refuse('delete_item', 'folder|windows|', 'closest is Windows Notes')
        self.assertTrue(self.prepare('rename_item', 'folder|windows|ideas').source.endswith('Windows Notes'))

    def test_vague_requests(self):
        for asked in ['it', 'everything', 'all files', 'all my photos', 'this file']:
            with self.subTest(asked=asked):
                self.refuse('delete_item', f'any|{asked}|', 'Name one')

    def test_main_folders_are_protected(self):
        self.refuse('delete_item', 'folder|documents|', 'main folders')
        self.refuse('move_item', 'folder|documents|Projects', 'main folders')

    def test_refused_when_the_bin_cannot_keep_it(self):
        with patch('file_changes.bin_room', return_value=0):
            self.refuse('delete_item', 'any|draft|', 'no Recycle Bin')
        with patch('file_changes.bin_room', return_value=3):
            self.refuse('delete_item', 'any|draft|', 'too big')
        with patch('file_changes.measure', return_value=None):
            self.refuse('delete_item', 'folder|projects|', 'too big')

    def test_a_different_file_in_its_place_is_left_alone(self):
        change = self.prepare('delete_item', 'any|draft|')
        path = self.home / 'Documents/Draft.docx'
        path.unlink()
        path.write_text('someone else’s new file', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'since you asked'):
            file_changes.apply(change, self.known)
        self.assertTrue(path.exists())

    def test_name_taken_after_asking_is_not_overwritten(self):
        change = self.prepare('rename_item', 'any|draft|essay')
        (self.home / 'Documents/essay.docx').write_text('keep me')
        with self.assertRaisesRegex(ValueError, 'already has'):
            file_changes.apply(change, self.known)
        self.assertEqual((self.home / 'Documents/essay.docx').read_text(), 'keep me')

    def test_desktop_needs_a_confirmed_exact_change(self):
        desktop, change = Desktop({}), self.prepare('delete_item', 'any|draft|')
        for command, confirmed in [(change, False), (Command('delete_item', 'any|draft|'), True)]:
            with self.assertRaisesRegex(ValueError, 'confirmed first'):
                desktop.execute(command, 0, confirmed)
        self.assertEqual(self.recycled, [])


class ProtectionTests(unittest.TestCase):
    def test_places_that_must_not_change(self):
        for path in ['C:\\', 'C:\\Windows\\notepad.exe', 'C:\\Program Files\\App', 'C:\\Users', str(Path.home()),
                     str(Path.home() / 'AppData' / 'Roaming'), str(file_changes.ROOT), str(file_changes.ROOT / 'app.py'),
                     str(file_changes.ROOT.parent)]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                file_changes.check_allowed(path, {})


class FlowTests(unittest.TestCase):
    def app(self):
        app = fake_app()
        app.status, app.set_busy, app.events = MagicMock(), MagicMock(), MagicMock()
        return app

    def test_request_is_prepared_not_executed(self):
        app, change = self.app(), MagicMock(question='Delete?', detail='From here')
        app.desktop.prepare_change.return_value = change
        app.handle_control(Command('delete_item', 'any|report|'), 5)
        for _ in range(100):
            if app.events.put.called:
                break
            time.sleep(0.01)
        kind, value = app.events.put.call_args[0][0]
        self.assertEqual(kind, 'prepared')
        app.execute_control.assert_not_called()
        app.ask_change(*value)
        self.assertIs(app.pending_action[0], change)
        app.handle_control(Command('confirm_action'), 5)
        app.execute_control.assert_called_once_with(change, 5, confirmed=True)

    def test_stopping_while_searching_drops_the_request(self):
        app, stopped = self.app(), threading.Event()
        stopped.set()
        app.ask_change(MagicMock(), 5, stopped)
        self.assertIsNone(app.pending_action)


if __name__ == '__main__':
    unittest.main()
