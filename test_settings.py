import unittest
from dashboard import validated_settings


VALUES = {'wake_phrase': 'assistant', 'voice_threshold': '0.012', 'max_utterance_seconds': '12',
          'speech_rate': '170', 'whisper_model': 'base.en', 'ollama_model': 'llama3.2:latest',
          'spotify_client_id': '', 'allow_web': True, 'allow_youtube': True, 'allow_spotify': False, 'allow_screen_control': True}


class SettingsTests(unittest.TestCase):
    def test_capsule_settings(self):
        updated = validated_settings({}, VALUES | {'pill_only': False, 'pill_roam': True, 'wake_on_start': False}, None)
        self.assertEqual((updated['pill_only'], updated['pill_roam'], updated['wake_effect']), (False, True, 'off'))
        self.assertEqual(validated_settings({'wake_effect': 'off'}, VALUES | {'wake_on_start': True}, None)['wake_effect'], 'start')
        self.assertEqual(validated_settings({'wake_effect': 'every'}, VALUES | {'wake_on_start': True}, None)['wake_effect'], 'every')
        self.assertNotIn('wake_effect', validated_settings({}, VALUES, None))  # Windows has no such setting.

    def test_preserves_advanced_paths_and_saved_player(self):
        original = {'applications': {'editor': 'C:/editor.exe'}, 'spotify_device_id': 'laptop'}
        updated = validated_settings(original, VALUES, 2)
        self.assertEqual(updated['applications'], original['applications'])
        self.assertEqual(updated['spotify_device_id'], 'laptop')
        self.assertEqual(updated['microphone_device'], 2)
        self.assertNotIn('wake_phrase', original)

    def test_invalid_values_rejected_before_save(self):
        for key, value in [('voice_threshold', 'nan'), ('voice_threshold', '0'), ('speech_rate', 'slow'),
                           ('max_utterance_seconds', '1000'), ('wake_phrase', ''),
                           ('whisper_model', 'unknown')]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validated_settings({}, VALUES | {key: value}, None)

    def test_wake_and_flags_apply(self):
        updated = validated_settings({}, VALUES | {'wake_phrase': 'Hey Assistant', 'allow_web': False}, None)
        self.assertEqual(updated['wake_phrase'], 'hey assistant')
        self.assertFalse(updated['allow_web'])


if __name__ == '__main__':
    unittest.main()
