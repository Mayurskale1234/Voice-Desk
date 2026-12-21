import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import mac_apps
import mac_window
import talk
from app import TASKS
from desktop import Command, Desktop, fast_command

NAMES = ['Calculator', 'Calendar', 'Chrome-Stats', 'WhatsApp', 'Visual Studio Code', 'zoom.us', 'Safari', 'Notes', 'Finder', 'Terminal', 'Music']


class AppTests(unittest.TestCase):
    def test_names_people_say(self):
        with patch('mac_apps.default_browser', return_value='Safari'):
            for said, name in {'whatsapp': 'WhatsApp', 'the calculator app': 'Calculator', 'VS Code': 'Visual Studio Code', 'zoom': 'zoom.us', 'Apple Music': 'Music', 'apple notes': 'Notes', 'Google Chrome': '', 'Microsoft Word': '', 'browser': 'Safari', 'chrome': '', 'spotify': ''}.items():
                self.assertEqual(mac_apps.named(said, NAMES), name, said)
        self.assertEqual(mac_apps.named('calender', NAMES, 1), 'Calendar')

    def test_close_all_keeps_finder_terminals_and_itself(self):
        def app(pid):
            return SimpleNamespace(processIdentifier=lambda: pid, terminate=MagicMock(), isTerminated=lambda: True)
        apps = [('Music', app(5)), ('Finder', app(6)), ('Terminal', app(7)), ('Code', app(8))]
        with patch('mac_apps.running', return_value=apps), patch('mac_apps.ours', return_value={8}):
            ask = mac_apps.close('all apps')
            self.assertEqual((ask.question, ask.detail[:5]), ('Close 1 apps?', 'Music'))
            self.assertFalse(apps[0][1].terminate.called)
            for name in ('terminal', 'music'):  # Closing always asks first.
                self.assertIsInstance(mac_apps.close(name), mac_apps.Ask)
            self.assertFalse(apps[0][1].terminate.called)
            with self.assertRaises(ValueError):
                mac_apps.close('finder')

    def test_friendly_offers_are_for_installed_apps_only(self):
        apps = {'Music': '/System/Applications/Music.app', 'Zen': '/Applications/Zen.app', 'Foo': '/Applications/Foo.app', 'Terminal': '/System/Applications/Utilities/Terminal.app', '1Password': '/Applications/1Password.app'}
        with patch('mac_apps.installed', return_value=apps), patch('mac_apps.default_browser', return_value='Zen'):
            commands = [command for _, command in mac_apps.invitations()]
            self.assertEqual([c for c in commands if c[5:] in apps], ['open Music', 'open Zen', 'open Foo'])
            self.assertEqual(commands[1], 'play study music on YouTube')
            self.assertEqual([c for _, c in mac_apps.invitations(True)], ['open Music', 'play study music on YouTube'])
            self.assertNotIn('snap left', commands)
            everything = mac_apps.invitations(window=True)
            self.assertIn('snap left', [c for _, c in everything])
            for question, command in everything:
                self.assertTrue(command in talk.ASK or TASKS.fullmatch(command) or fast_command(command), command)

    def test_songs_are_found_the_way_people_say_them(self):
        songs = [('Tum Tak', 'A.R. Rahman, Javed Ali', '1'), ('Tere Ishk Mein', 'A.R. Rahman, Arijit Singh', '2'), ('Hollow', 'YOTTO', '3')]
        for said, song in {'tum tak song': '1', 'tum tuck': '1', 'play the song tum tak': '1', 'arijit singh': '2', 'hello': None, 'believer': None}.items():
            found = mac_apps.find_song(said.replace('play ', ''), songs)
            self.assertEqual(found and found[2], song, said)

    def test_found_programs_are_only_shown(self):
        from pathlib import Path
        with patch('mac_apps.installed', return_value={}), patch('mac_apps.files', return_value=[Path('/x/setup.sh')]), patch('mac_apps.subprocess.run') as run:
            self.assertIn('Showing', mac_apps.open_anything('setup'))
            self.assertEqual(run.call_args[0][0][:2], ['open', '-R'])

    def test_the_ai_can_only_pick_an_installed_app(self):
        with patch('mac_apps.installed', return_value=dict.fromkeys(NAMES, '')), patch('mac_apps.default_browser', return_value='Safari'):
            for said, name in [('Music', 'Music'), ('rm -rf', ''), ('none', '')]:
                reply = {'message': {'content': '{"app": "%s"}' % said}}
                self.assertEqual(mac_apps.choose('x', 'm', lambda *a: reply), name)


class SoundTests(unittest.TestCase):
    def osascript(self, out):
        return patch('mac_apps.subprocess.run', return_value=SimpleNamespace(stdout=out, returncode=0))

    def test_volume_says_where_it_is_now(self):
        with self.osascript('40|false\n') as run:
            self.assertEqual(mac_apps.volume('set_volume', 40), 'Volume set to 40%.')
            self.assertIn('output volume 40', run.call_args[0][0][2])
            self.assertIn('output muted false', run.call_args[0][0][2])  # A set volume is heard.
        with self.osascript('40|true\n'):
            self.assertEqual(mac_apps.volume('volume_level'), 'The sound is muted. The volume is set to 40%.')
            self.assertEqual(mac_apps.volume('mute'), 'Muted.')
        with self.osascript('52|false\n') as run:
            self.assertEqual(mac_apps.volume('volume_up'), 'Turned it up to 52%.')
            self.assertIn('output muted false', run.call_args[0][0][2])  # Louder also unmutes.
            self.assertEqual(mac_apps.volume('unmute'), 'Sound is back on, at 52%.')
        with self.osascript('missing value|false\n'):
            self.assertIn('can’t be changed', mac_apps.volume('volume_up'))

    def test_pause_and_resume_go_where_asked_or_where_it_plays(self):
        with patch('mac_apps.video_button', return_value='video') as video, patch('mac_apps.player', return_value='music') as player, \
                patch('mac_apps.play_music', return_value='library') as library, patch('mac_apps.browser_playing', return_value=False) as browser:
            with patch('mac_apps.player_states', return_value={'Music': 'playing'}):
                self.assertEqual(mac_apps.pause_or_resume('pause_music', 'YouTube'), 'video')
                video.assert_called_with(True)
                self.assertEqual(mac_apps.pause_or_resume('resume_music', 'Music'), 'library')
                self.assertEqual(mac_apps.pause_or_resume('pause_music'), 'music')
            with patch('mac_apps.player_states', return_value={'Music': 'paused'}):
                browser.return_value = True  # Only the browser makes sound, so the video is paused.
                self.assertEqual(mac_apps.pause_or_resume('pause_music'), 'video')
            with patch('mac_apps.player_states', return_value={}):
                self.assertEqual(mac_apps.pause_or_resume('resume_music'), 'video')
                video.assert_called_with(False)
            library.assert_called_once_with('')

    def test_video_button_presses_youtubes_own_button(self):
        button = object()
        labels = {button: 'Pause (k)'}
        with patch('mac_apps.running', return_value=[('Google Chrome', SimpleNamespace(processIdentifier=lambda: 9))]), \
                patch('mac_apps.front_browser', return_value=9), patch('mac_window.allowed'), patch('mac_window.window_of'), \
                patch('mac_window.walk', return_value=[('AXButton', button)]), patch('mac_window.label', side_effect=labels.get), \
                patch('ApplicationServices.AXUIElementPerformAction', return_value=0) as press:
            self.assertEqual(mac_apps.video_button(True), 'Paused the video.')
            press.assert_called_once_with(button, 'AXPress')
            self.assertEqual(mac_apps.video_button(False), 'The video is already playing.')
            press.assert_called_once()


class WindowTests(unittest.TestCase):
    def test_click_prefers_the_whole_name(self):
        menus = [('New Window', 'File menu', 1), ('New Tab', 'File menu', 2)]
        for said, inside, name in [('new tab', [], 'New Tab'), ('Send button', [('Send', 'button', 3)], 'Send')]:
            with patch('mac_window.allowed'), patch('mac_window.controls', return_value=inside), patch('mac_window.menu_items', return_value=menus), \
                    patch('mac_window.careful', side_effect=lambda pid, choice: choice[0]):
                self.assertEqual(mac_window.run('click|' + said, 1), name)

    def test_phrases(self):
        for said, value in {'click New Message': 'click|New Message', 'press the Send button': 'click|Send button', 'click new tab': 'click|new tab', 'what’s on this window': 'look', 'read this page': 'read',
                            'search for whales here': 'search|whales', 'which apps are open': 'apps', 'hide Music': 'hide|Music'}.items():
            self.assertEqual(mac_window.parse(said), value, said)
        for said in ['open Safari', 'hide the sidebar', 'what is the moon', 'read the essay']:
            self.assertIsNone(mac_window.parse(said), said)
        with patch('desktop.sys', SimpleNamespace(platform='darwin')):
            self.assertEqual(fast_command('press enter'), Command('enter'))
            self.assertEqual(fast_command('click'), Command('click'))

    def test_risky_buttons_wait_for_a_yes(self):
        with patch('mac_window.mac.app_name', return_value='Mail'), patch('mac_window.press', return_value='Clicked') as press:
            ask = mac_window.careful(1, ('Send', 'button', 'x'))
            self.assertIsInstance(ask, mac_apps.Ask)
            press.assert_not_called()
            with self.assertRaises(ValueError):
                Desktop({}).execute(ask, 1)
            self.assertEqual(Desktop({}).execute(ask, 1, confirmed=True), 'Clicked')
            self.assertEqual(mac_window.careful(1, ('New Message', 'button', 'x')), 'Clicked')
            self.assertIsInstance(mac_window.careful(1, ('New Message', 'button', 'x'), ask=True), mac_apps.Ask)

    def test_secret_apps_are_off_limits(self):
        for name in ['Passwords', 'Terminal', '1Password', 'Claude']:
            with patch('mac_window.mac.app_name', return_value=name), patch('mac_window.ms.bundle', return_value=''), self.assertRaises(ValueError):
                mac_window.allowed(5)

    def test_the_ai_cannot_use_the_window_by_itself(self):
        from app import understood
        with patch('desktop.sys', SimpleNamespace(platform='darwin')):
            self.assertIsNone(understood('click Send', 'click send'))


if __name__ == '__main__':
    unittest.main()
