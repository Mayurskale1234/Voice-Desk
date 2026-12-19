"""Writing checks. Nothing here types, opens a window, or uses the AI."""
import threading
import unittest
from unittest.mock import MagicMock, patch
import writer
from desktop import Command, fast_command
from screen import Element, Screen
from test_app_flow import fake_app


def wrote(what, notepad='', unfinished=''):
    return Command('write', f'compose|{notepad}|{unfinished}|{what}')


class RequestTests(unittest.TestCase):
    def test_requests_for_text_are_composed(self):
        for said, command in [
                ('Write an essay on AI.', wrote('an essay on AI')),
                ('write essay on AI', wrote('essay on AI')),
                ('please write me a short funny poem about rain', wrote('me a short funny poem about rain')),
                ('can you write a 200 word essay about climate change', wrote('a 200 word essay about climate change')),
                ('type an essay on AI', wrote('an essay on AI')),
                ('write an email to my teacher saying I am ill', wrote('an email to my teacher saying I am ill')),
                ('write about the solar system', wrote('about the solar system')),
                ('give me five facts about whales', wrote('me five facts about whales')),
                ('compose a letter', wrote('a letter')),
                ('open Notepad and write an essay on AI', wrote('an essay on AI', 'notepad')),
                ('write a story about a dragon in Notepad', wrote('a story about a dragon', 'notepad')),
                ('write an email to Sam about lunch and send it', wrote('an email to Sam about lunch', '', 'sent'))]:
            self.assertEqual(fast_command(said), command, said)

    def test_plain_words_are_typed_as_said(self):
        for said, words in [('type Hello, Sam!', 'Hello, Sam!'), ('write hello world', 'hello world'), ('write down my number is 12', 'my number is 12'),
                            ('write I have some ideas about life', 'I have some ideas about life'), ('write the report is late', 'the report is late'),
                            ('type a list is enough', 'a list is enough'), ('type café', 'café')]:
            self.assertEqual(fast_command(said), Command('type', words), said)
        self.assertEqual(fast_command('open Notepad and type hello'), Command('write', 'type|notepad||hello'))

    def test_other_commands_are_left_alone(self):
        for said in ['open Notepad', 'make it louder', 'create folder school', 'find my essay', 'delete file essay', 'search Google for an essay on AI', 'give me a minute']:
            command = fast_command(said)
            self.assertFalse(command and command.name in ('write', 'type'), said)
        self.assertEqual(fast_command('type it'), Command('type_draft'))


class TextTests(unittest.TestCase):
    def test_only_plain_text_is_left(self):
        raw = 'Sure! Here is an essay on AI:\n\n# **Artificial Intelligence**\n\n\n\nIt *is* here.  \n* one\n\x07* two'
        self.assertEqual(writer.tidy(raw), 'Artificial Intelligence\n\nIt *is* here.\n- one\n- two')
        self.assertEqual(writer.tidy('Dear Sam,\n\nHere is the plan:\nRest.'), 'Dear Sam,\n\nHere is the plan:\nRest.')

    def test_cloud_models_and_empty_answers_are_refused(self):
        with self.assertRaises(ValueError):
            writer.compose('an essay', 'gpt-cloud', MagicMock())
        with self.assertRaises(ValueError):
            writer.compose('an essay', 'llama3.2', lambda *_: {'message': {'content': ' \n'}})


class PlaceTests(unittest.TestCase):
    def box_in(self, app, **more):
        element = Element(1, 'text box', more.pop('name', 'Message'), (0, 0, 300, more.pop('height', 200)), focused=True, editable=True, **more)
        with patch('writer.computer.window_in_front', return_value=(7, 'Title', app)), patch('writer.computer.program_of', return_value=app), \
                patch('writer.screens.read', return_value=Screen(7, 'Title', app, [element])):
            return writer.writing_box(7)

    def test_only_a_real_text_box_is_used(self):
        self.assertTrue(self.box_in('notepad'))
        self.assertIsNone(self.box_in('powershell'))
        self.assertIsNone(self.box_in('chrome', password=True))
        self.assertIsNone(self.box_in('chrome', name='Address and search bar'))
        self.assertIsNone(self.box_in('vscode', name='Terminal 1, powershell'))

    def type_into(self, app, text, height=200, fronts=None, pasted=False):
        pg, typed = MagicMock(), []
        desktop = MagicMock()
        desktop.foreground.side_effect = (lambda: 7) if fronts is None else fronts
        box = Element(1, 'text box', 'Message', (0, 0, 300, height), focused=True, editable=True)
        def quickly(line, keep_going):
            if not keep_going():
                return 0
            typed.append(line)
            return len(line)
        with patch('writer.computer.window_in_front', return_value=(7, 'Title', app)), patch('writer.screens.mouse', return_value=pg), \
                patch('writer.screens.type_counted', quickly), patch('writer.screens.type_text'), patch('writer.screens.paste', return_value=pasted) as paste, patch('writer.ctypes') as system:
            system.windll.user32.GetAsyncKeyState.return_value = 0
            return writer.type_in(desktop, 7, box, text, threading.Event()), pg, typed

    def test_enter_is_only_pressed_in_writing_apps(self):
        left, pg, typed = self.type_into('notepad', 'Title\n\nText')
        self.assertEqual((left, typed, pg.press.call_count), ('', ['Title', '', 'Text'], 2))
        _, pg, _ = self.type_into('whatsapp', 'Title\n\nText')
        pg.press.assert_not_called()
        pg.hotkey.assert_called_with('shift', 'enter')
        _, pg, _ = self.type_into('chrome', 'Title\n\nText', height=30)
        pg.press.assert_not_called()
        pg.hotkey.assert_not_called()

    def test_long_text_is_pasted_and_checked(self):
        text = 'A long text about whales. ' * 10
        with patch('writer.arrived', return_value=True):
            left, pg, typed = self.type_into('whatsapp', text, pasted=True)
        self.assertEqual((left, typed), ('', []))
        pg.press.assert_not_called()
        self.assertEqual(self.type_into('notepad', text)[2], [text])  # A picture is copied: type instead.
        with patch('writer.arrived', return_value=False):
            self.assertEqual(self.type_into('notepad', text, pasted=True)[0], text)

    def test_what_was_not_typed_is_kept(self):
        fronts = iter([7, 7, 7, 99, 99, 99])
        left, _, typed = self.type_into('notepad', 'One\nTwo\nThree', fronts=lambda: next(fronts))
        self.assertEqual((''.join(typed) + left).replace('\n', ''), 'OneTwoThree')
        self.assertTrue(left)

    def test_nothing_is_typed_after_the_owner_moved_on(self):
        desktop = MagicMock(foreground=lambda: 99, is_ours=lambda handle: False)
        with patch('writer.type_in') as typing, patch('writer.new_note') as note:
            self.assertEqual(writer.place(desktop, 'Essay', 7, False, threading.Event()), 'Essay')
        typing.assert_not_called()
        note.assert_not_called()


class RewordTests(unittest.TestCase):
    def test_only_commands_naming_what_was_said(self):
        from app import understood
        self.assertEqual(understood('open Downloads', 'I want to look at my downloads'), Command('open_item', 'Downloads'))
        self.assertEqual(understood('volume down', 'turn the sound down a little'), Command('volume_down'))
        self.assertEqual(understood('write a letter to my landlord', 'I need to write a letter to my landlord'), wrote('a letter to my landlord'))
        for said, text in [('close calculator', 'delete my old report'), ('open folder <name>', 'find my maths homework'), ('empty', 'what time is it'),
                           ('delete file old report', 'delete my old report'), ('type hello', 'say hello'), ('confirm action', 'yes do it'),
                           ('take control and open Word', 'open Word and type hello'), ('rename a to b', 'rename a to b')]:
            self.assertIsNone(understood(said, text), said)


class AppTests(unittest.TestCase):
    def test_type_it_needs_something_written(self):
        app = fake_app()
        with self.assertRaisesRegex(ValueError, 'nothing waiting'):
            app.handle_control(Command('type_draft'), 1)

    def test_the_ai_cannot_ask_for_writing(self):
        from core import validate_intent
        for name in ['write', 'type_draft']:
            with self.assertRaises(ValueError):
                validate_intent({'action': 'desktop', 'title': 'compose|||x', 'date': '', 'time': '', 'delay_minutes': 0, 'query': name, 'folder': '', 'message': ''})


if __name__ == '__main__':
    unittest.main()
