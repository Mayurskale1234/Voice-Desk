"""macOS writing checks. Nothing here types, opens an app, or touches the real clipboard."""
import sys
import threading
import unittest
from unittest.mock import MagicMock, patch
import mac_screen
import writer
from desktop import Command, fast_command
from screen import Element


def box(value=''):
    return Element(1, 'text box', '', (0, 0, 0, 0), value, focused=True, editable=True)

if sys.platform == 'darwin':
    import AppKit, ApplicationServices, Quartz  # noqa: before any test swaps modules, because they can't load twice


class BoxTests(unittest.TestCase):
    def box_in(self, app='Notes', can_change=True, **attributes):
        values = {'AXFocusedUIElement': 'element', 'AXRole': 'AXTextArea', 'AXValue': 'Old text'} | attributes
        with patch('mac_screen.attribute', lambda element, name: values.get(name)), patch('mac_screen.settable', return_value=can_change), \
                patch('mac_screen.mac.app_name', return_value=app), patch('mac_screen.bundle', return_value=''), \
                patch.dict('sys.modules', {'ApplicationServices': MagicMock()}):
            return mac_screen.writing_box(7)

    def test_only_a_real_text_box_is_used(self):
        self.assertEqual(self.box_in().value, 'Old text')
        for refused in [dict(app='Ghostty'), dict(app='Terminal'), dict(app='1Password'), dict(app='Claude'), dict(can_change=False),
                        dict(AXRole='AXOutline'), dict(AXFocusedUIElement=None), dict(AXSubrole='AXSecureTextField'),
                        dict(AXSubrole='AXSearchField'), dict(AXDescription='Address and search bar'), dict(AXDescription='Terminal 1, zsh')]:
            self.assertIsNone(self.box_in(**refused), refused)


class PlaceTests(unittest.TestCase):
    def place(self, page='', boxes=(), front=7, stop=None, target=7):
        desktop = MagicMock(foreground=lambda: front, is_ours=lambda pid: pid == 1)
        with patch('mac_screen.mac.require_accessibility'), patch('mac_screen.writing_box', side_effect=list(boxes)), \
                patch('mac_screen.new_page', return_value=front) as new, patch('mac_screen.paste') as paste, \
                patch('mac_screen.escape_pressed', return_value=False):
            left = mac_screen.place(desktop, 'Essay', target, page, stop or threading.Event())
        return left, new, paste

    def test_writes_at_the_cursor_in_the_open_note(self):
        left, new, paste = self.place(boxes=[box('Mine'), box('Mine Essay')])
        self.assertEqual(left, '')
        new.assert_not_called()
        self.assertEqual(paste.call_args.args[0], 'Essay')

    def test_new_note_when_nothing_is_being_edited_or_one_is_named(self):
        self.assertEqual(self.place(boxes=[None, box('Essay')])[1].call_args.args[1], 'notes')
        self.assertEqual(self.place(boxes=[box('Essay')], target=1)[1].call_args.args[1], 'notes')
        self.assertEqual(self.place('notepad', boxes=[box('Essay')])[1].call_args.args[1], 'notepad')

    def test_text_is_kept_when_it_did_not_arrive_or_was_stopped(self):
        self.assertEqual(self.place(boxes=[box('Mine'), box('Mine')])[0], 'Essay')
        stopped = threading.Event()
        stopped.set()
        left, _, paste = self.place(boxes=[box('Mine')], stop=stopped)
        self.assertEqual(left, 'Essay')
        paste.assert_not_called()

    def test_new_page_is_never_one_with_text_in_it(self):
        stop = MagicMock(wait=lambda seconds: False)
        ready = [None, True]  # The menu isn't ready the first time.
        with patch('mac_screen.mac.open_app'), patch('mac_screen.bundle', return_value='com.apple.Notes'), \
                patch('mac_screen.menu_command', return_value='item'), patch('mac_screen.attribute', lambda item, name: ready.pop(0)), \
                patch('mac_screen.command') as press, patch('mac_screen.writing_box', side_effect=[box('Mine'), None, box()]):
            self.assertEqual(mac_screen.new_page(MagicMock(foreground=lambda: 7), 'notes', stop), 7)
        press.assert_called_once_with(7, 'N')
        with patch('mac_screen.mac.open_app'), patch('mac_screen.bundle', return_value='com.apple.Safari'), patch('mac_screen.command') as press:
            with self.assertRaises(ValueError):
                mac_screen.new_page(MagicMock(foreground=lambda: 7), 'notes', stop)
        press.assert_not_called()


class FakeBox:
    """A text box that behaves like the one in Notes."""
    def __init__(self, text='', cursor=0, selected=0, works=True):
        self.text, self.at, self.works = text, (cursor, selected), works

    def length(self):
        return len(self.text)

    def selection(self):
        return self.at

    def replace(self, start, length, text):
        if self.works:
            self.text = self.text[:start] + text + self.text[start+length:]
        return True


class LiveTests(unittest.TestCase):
    def live(self, box, error=None):
        desktop = MagicMock(foreground=lambda: 7, is_ours=lambda pid: False)
        with patch('mac_screen.destination', side_effect=error, return_value=7), patch('mac_screen.TextBox', return_value=box), \
                patch('mac_screen.escape_pressed', return_value=False):
            live = mac_screen.Live(desktop, 7, '', threading.Event())
            live.opening.join()
        self.addCleanup(live.finished.set)
        return live

    def test_words_go_in_as_they_come_at_the_cursor(self):
        box = FakeBox('Before. After.', cursor=8)
        live = self.live(box)
        live.add('Whales')
        self.assertEqual(box.text, 'Before. WhalesAfter.')
        live.add('Whales sing')
        self.assertEqual((live.finish('Whales sing. '), box.text), ('', 'Before. Whales sing. After.'))

    def test_selected_text_is_replaced_once(self):
        box = FakeBox('Keep old keep', cursor=5, selected=3)
        live = self.live(box)
        live.add('new')
        self.assertEqual((live.finish('new words'), box.text), ('', 'Keep new words keep'))

    def test_it_stops_when_the_owner_changes_the_text(self):
        box = FakeBox()
        live = self.live(box)
        live.add('One ')
        box.text = 'Another note'
        live.add('One two ')
        self.assertEqual((live.finish('One two three'), box.text), ('two three', 'Another note'))

    def test_a_late_correction_replaces_only_its_own_words(self):
        box = FakeBox('Mine. ', cursor=6)
        live = self.live(box)
        live.add('Here *is')
        self.assertEqual((live.finish('Here is'), box.text), ('', 'Mine. Here is'))

    def test_other_apps_get_it_pasted_at_the_end(self):
        live = self.live(FakeBox(works=False))
        live.add('Essay')
        with patch('mac_screen.paste_at_cursor', return_value='') as paste:
            self.assertEqual(live.finish('Essay on AI'), '')
        self.assertEqual(paste.call_args.args[1:3], (7, 'Essay on AI'))

    def test_a_page_that_did_not_open_is_reported(self):
        with self.assertRaisesRegex(ValueError, 'empty page'):
            self.live(FakeBox(), ValueError('no empty page')).finish('Essay')


class CommandTests(unittest.TestCase):
    def command(self, item, error=0, keys_allowed=False):
        system = MagicMock()
        system.AXUIElementPerformAction.return_value = error
        with patch('mac_screen.menu_command', return_value=item), patch('mac_screen.press_command') as keys, patch('mac_screen.mac.app_name', return_value='Notes'), \
                patch('mac_screen.mac.keys_allowed', return_value=keys_allowed), patch.dict('sys.modules', {'ApplicationServices': system}):
            mac_screen.command(7, 'V')
        return keys.called

    def test_menu_is_used_and_keys_only_when_allowed(self):
        self.assertFalse(self.command('item'))
        self.assertTrue(self.command(None, keys_allowed=True))
        for item, error in [(None, 0), ('item', -25211)]:  # Never reports success for keys that macOS drops.
            with self.assertRaisesRegex(ValueError, 'Notes'):
                self.command(item, error)

    def test_menu_item_is_found_by_its_shortcut(self):
        tree = {('bar', 'AXChildren'): ['apple', 'edit'], ('apple', 'AXChildren'): ['m0'], ('m0', 'AXChildren'): ['wrong'], ('edit', 'AXChildren'): ['m1'],
                ('m1', 'AXChildren'): ['match style', 'paste'], ('app', 'AXMenuBar'): 'bar', ('wrong', 'AXMenuItemCmdChar'): 'V',
                ('match style', 'AXMenuItemCmdChar'): 'V', ('match style', 'AXMenuItemCmdModifiers'): 3, ('paste', 'AXMenuItemCmdChar'): 'V', ('paste', 'AXMenuItemCmdModifiers'): 0}
        system = MagicMock()
        system.AXUIElementCreateApplication.return_value = 'app'
        with patch('mac_screen.attribute', lambda element, name: tree.get((element, name))), patch.dict('sys.modules', {'ApplicationServices': system}):
            self.assertEqual(mac_screen.menu_command(7, 'V'), 'paste')
            self.assertIsNone(mac_screen.menu_command(7, 'N'))


@unittest.skipUnless(sys.platform == 'darwin', 'Notes and the Mac clipboard')
class MacOnlyTests(unittest.TestCase):
    def test_requests_that_name_notes(self):
        for said, command in [('open Notes and write an essay on AI', 'compose|notes||an essay on AI'),
                              ('write an essay on AI in the Notes app', 'compose|notes||an essay on AI'),
                              ('write a poem about rain in a new note', 'compose|notes||a poem about rain'),
                              ('write an essay on AI in TextEdit', 'compose|notepad||an essay on AI'),
                              ('write some notes about plants', 'compose|||some notes about plants')]:
            self.assertEqual(fast_command(said), Command('write', command), said)

    def test_what_was_copied_is_put_back(self):
        from AppKit import NSPasteboard, NSPasteboardTypePNG, NSPasteboardTypeString
        from Foundation import NSData
        board, seen = NSPasteboard.pasteboardWithUniqueName(), []
        picture = NSData.dataWithBytes_length_(b'picture', 7)
        board.clearContents()
        board.setData_forType_(picture, NSPasteboardTypePNG)
        board.setString_forType_('mine', NSPasteboardTypeString)
        with patch('mac_screen.time.sleep'):
            mac_screen.paste('Essay\n\nText', lambda: seen.append(board.stringForType_(NSPasteboardTypeString)), board)
            self.assertEqual(seen, ['Essay\n\nText'])
            self.assertEqual((board.stringForType_(NSPasteboardTypeString), bytes(board.dataForType_(NSPasteboardTypePNG))), ('mine', b'picture'))
            mac_screen.paste('Essay', lambda: (board.clearContents(), board.setString_forType_('newer', NSPasteboardTypeString)), board)
        self.assertEqual(board.stringForType_(NSPasteboardTypeString), 'newer')
        board.releaseGlobally()

    def test_missing_permission_is_said_before_the_ai_starts(self):
        import screen
        with patch('mac_desktop.accessibility_trusted', return_value=False), self.assertRaisesRegex(ValueError, 'Accessibility'):
            screen.start_thread()


if __name__ == '__main__':
    unittest.main()
