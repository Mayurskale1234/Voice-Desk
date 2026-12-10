import threading
import unittest
from unittest.mock import MagicMock, patch
from desktop import Command, Desktop, fast_command, validate
from online import run_online
from spotify_control import SpotifyControl, choose_device, search_query

CONFIG = {'allow_web': True, 'allow_youtube': True, 'allow_spotify': True}
DEVICE = {'id': 'laptop-id', 'name': 'My laptop', 'is_restricted': False}


class OnlineTests(unittest.TestCase):
    def test_google_youtube_spotify_phrases(self):
        examples = {
            'Search Google for solar systems': Command('web_search', 'solar systems'),
            'Google Python tutorials': Command('web_search', 'Python tutorials'),
            'Open my YouTube and search for physics': Command('youtube_search', 'physics'),
            'Search for solar cells on YouTube': Command('youtube_search', 'solar cells'),
            'Play Ocean by Artist on Spotify': Command('spotify_play', 'Ocean by Artist'),
            'Open YouTube and play study music': Command('youtube_play', 'study music'),
            'Search Spotify for Ocean': Command('spotify_search', 'Ocean'),
            'Pause Spotify': Command('spotify_pause'),
            'Resume Spotify': Command('spotify_resume'),
            'Open Spotify app': Command('open_app', 'spotify'),
        }
        for phrase, expected in examples.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(fast_command(phrase), expected)

    def test_dictation_not_interpreted_as_online_action(self):
        self.assertEqual(fast_command('Type search Google for cats'), Command('type', 'search Google for cats'))

    def test_search_url_encodes_query_without_extra_parameters(self):
        with patch('online.webbrowser.open', return_value=True) as browser:
            result = run_online('web_search', 'a & b # c', CONFIG)
            browser.assert_called_once_with('https://www.google.com/search?q=a+%26+b+%23+c', new=2)
            self.assertIn('search results', result)

    def test_youtube_search_does_not_attempt_playback(self):
        with patch('online.webbrowser.open', return_value=True) as browser, patch('online.youtube_play') as play:
            run_online('youtube_search', 'physics', CONFIG)
            play.assert_not_called()
            browser.assert_called_once_with('https://www.youtube.com/results?search_query=physics', new=2)

    def test_empty_search_rejected(self):
        with self.assertRaises(ValueError):
            validate(Command('spotify_play', ''))

    def test_disabled_services_make_no_browser_request(self):
        with patch('online.webbrowser.open') as browser:
            for name, query in [('web_search', 'x'), ('youtube_play', 'x'), ('spotify_search', 'x')]:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    run_online(name, query, {})
            browser.assert_not_called()

    def test_missing_youtube_dependency_reports_search_only(self):
        with patch.dict('sys.modules', {'yt_dlp': None}), patch('online.webbrowser.open', return_value=True):
            result = run_online('youtube_play', 'study music', CONFIG)
            self.assertIn('search results', result)
            self.assertIn('needs yt-dlp', result)

    def test_youtube_first_video_validated_and_opened(self):
        module = MagicMock()
        module.YoutubeDL.return_value.__enter__.return_value.extract_info.return_value = {'entries': [{'id': 'Abc123_-xyz'}]}
        with patch.dict('sys.modules', {'yt_dlp': module}), patch('online.webbrowser.open', return_value=True) as browser:
            result = run_online('youtube_play', 'Ocean', CONFIG)
            browser.assert_called_once_with('https://www.youtube.com/watch?v=Abc123_-xyz&autoplay=1', new=2)
            self.assertIn('cannot verify', result)

    def test_missing_spotify_setup_is_not_reported_as_playing(self):
        with patch('online.webbrowser.open', return_value=True):
            result = run_online('spotify_play', 'Ocean', CONFIG)
            self.assertIn('No playback command was sent', result)

    def test_cancelled_request_does_not_open_browser(self):
        stop = threading.Event()
        stop.set()
        with patch('online.webbrowser.open') as browser, self.assertRaisesRegex(ValueError, 'cancelled'):
            run_online('web_search', 'cats', CONFIG, stop)
        browser.assert_not_called()

    def test_online_action_does_not_require_window_focus(self):
        with patch('desktop.run_online', return_value='opened') as online, patch.object(Desktop, 'focus') as focus:
            self.assertEqual(Desktop(CONFIG).execute(Command('youtube_search', 'physics')), 'opened')
            focus.assert_not_called()
            online.assert_called_once()


class SpotifyTests(unittest.TestCase):
    def client(self):
        client = MagicMock()
        client.devices.return_value = {'devices': [DEVICE]}
        client.search.return_value = {'tracks': {'items': [{
            'name': 'Ocean', 'uri': 'spotify:track:' + 'a'*22, 'artists': [{'name': 'Artist'}]}]}}
        return client

    def test_play_uses_selected_track_and_configured_player(self):
        client = self.client()
        result = SpotifyControl({'spotify_device_name': 'My laptop'}, client).run('spotify_play', 'Ocean by Artist')
        client.search.assert_called_once_with(q='track:"Ocean" artist:"Artist"', type='track', limit=1)
        client.start_playback.assert_called_once_with(device_id='laptop-id', uris=['spotify:track:' + 'a'*22])
        self.assertIn('accepted playback', result)

    def test_pause_and_resume_are_distinct_not_media_toggle(self):
        client = self.client()
        control = SpotifyControl({'spotify_device_name': 'My laptop'}, client)
        control.run('spotify_pause')
        client.pause_playback.assert_called_once_with(device_id='laptop-id')
        client.start_playback.assert_not_called()
        control.run('spotify_resume')
        client.start_playback.assert_called_once_with(device_id='laptop-id')

    def test_never_chooses_an_unconfigured_active_speaker(self):
        with self.assertRaises(ValueError):
            choose_device([{'id': 'remote', 'name': 'Living room', 'is_active': True}], {})

    def test_restricted_or_ambiguous_device_rejected(self):
        for devices in [[dict(DEVICE, is_restricted=True)], [DEVICE, dict(DEVICE, id='another')]]:
            with self.subTest(devices=devices), self.assertRaises(ValueError):
                choose_device(devices, {'spotify_device_name': 'My laptop'})

    def test_empty_search_does_not_play(self):
        client = self.client()
        client.search.return_value = {'tracks': {'items': []}}
        with self.assertRaisesRegex(ValueError, 'no matching'):
            SpotifyControl({'spotify_device_name': 'My laptop'}, client).run('spotify_play', 'unknown')
        client.start_playback.assert_not_called()

    def test_api_rejection_is_not_success(self):
        client = self.client()
        error = Exception('sensitive server details should not be returned')
        error.http_status = 403
        client.start_playback.side_effect = error
        with self.assertRaisesRegex(ValueError, 'Premium') as caught:
            SpotifyControl({'spotify_device_name': 'My laptop'}, client).run('spotify_play', 'Ocean')
        self.assertNotIn('sensitive', str(caught.exception))

    def test_stop_after_search_prevents_playback(self):
        client = self.client()
        stop = threading.Event()
        results = client.search.return_value
        def search(**kwargs):
            stop.set()
            return results
        client.search.side_effect = search
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            SpotifyControl({'spotify_device_name': 'My laptop'}, client).run('spotify_play', 'Ocean', stop)
        client.start_playback.assert_not_called()


if __name__ == '__main__':
    unittest.main()
