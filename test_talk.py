import unittest
import talk


class TalkTests(unittest.TestCase):
    def test_results_sound_human(self):
        self.assertEqual(talk.friendly('Done: open app notes'), 'I’ve opened Notes for you.')
        self.assertIn('I’ve deleted the last paragraph.', talk.friendly('Deleted the last paragraph.'))
        self.assertEqual(talk.friendly('Reading the title. Say “stop reading” to stop.'), '')
        self.assertEqual(talk.sorry('Nothing is selected. Select some text. More.'), 'Sorry, nothing is selected. Select some text.')

    def test_notepad_means_notes_on_a_mac(self):
        self.assertEqual(talk.for_mac('Open Notepad.'), ('Open Notes.', 'Did you mean Notes? You’re on a Mac, so I’ll open Notes.'))
        self.assertEqual(talk.for_mac('write an essay on AI in note pad')[0], 'write an essay on AI in Notes')
        self.assertIn('close Notes', talk.for_mac('close notepad')[1])
        for text in ['open notes', 'what is Notepad?']:
            self.assertEqual(talk.for_mac(text), (text, ''))

    def test_suggestions_are_real_commands_that_delete_nothing(self):
        import mac_notes
        from desktop import fast_command
        for name, value in [('open_app', 'notes'), ('write', 'compose|||an essay on AI'), ('note_edit', 'new|Trip'), ('note_edit', 'new|'), ('note_edit', 'read|all||'),
                            ('note_edit', 'delete|paragraph|last|1'), ('note_edit', 'style|bold|title||'), ('note_edit', 'menu|pin'), ('note_edit', 'search|x'), ('note_remove', 'note|'), ('open_app', 'safari'), ('switch_to', 'Music')]:
            ideas = talk.suggestions(name, value)
            self.assertTrue(ideas, (name, value))
            for question, command in ideas:
                self.assertTrue(question.endswith('?'))
                if command in talk.ASK:
                    continue
                found = mac_notes.parse(command) or fast_command(command)
                self.assertTrue(found, command)
                self.assertNotIn('remove', str(found))

    def test_small_talk_topic_and_yes(self):
        self.assertTrue(talk.small_talk('How are you today?'))
        self.assertEqual(talk.small_talk('How are you made?'), '')
        self.assertEqual(talk.topic('What is photosynthesis?'), 'photosynthesis')
        self.assertEqual(talk.topic('what is the time?'), '')
        self.assertTrue(talk.agrees('Yes, please do it.'))
        self.assertFalse(talk.agrees('yes open notes'))

    def test_a_note_is_read_in_pieces(self):
        self.assertEqual(talk.passages('My Day\n\nI got up. It was sunny.\n'), ['My Day', 'I got up. It was sunny.'])

    def test_talk_and_commands(self):
        for text in ['How are you?', 'what is photosynthesis', 'Tell me a joke', 'thank you', 'What’s the time?']:
            self.assertTrue(talk.is_talk(text), text)
        for text in ['make it louder please now', 'what are my tasks', 'find the thing', 'remind me to stretch']:
            self.assertFalse(talk.is_talk(text), text)

    def test_sentences_are_said_as_they_finish(self):
        said = []
        s = talk.Sentences(said.append)
        for text in ['Hi', 'Hi there. I', 'Hi there. I am 3.5 years', 'Hi there. I am 3.5 years old! Bye']:
            s.add(text)
        self.assertEqual(said, ['Hi there.', 'I am 3.5 years old!'])
        s.add('Hi there. I am 3.5 years old! Bye', last=True)
        self.assertEqual(said[-1], 'Bye')

    def test_it_never_says_the_wake_phrase(self):
        self.assertEqual(talk.aloud('Say Assistant, confirm action. I am your assistant.'), 'Say confirm action. I am your helper.')

        self.assertEqual(talk.aloud('Leo Tolstoy wrote it. Say Leo, stop.', 'leo'), 'Tolstoy wrote it. Say stop.')
        self.assertIn('I’m Leo', talk.aloud(talk.small_talk('What is your name?', 'Leo'), 'leo'))

    def test_it_never_talks_about_access(self):
        self.assertEqual(talk.gentle('Sorry, I’m not able to access your browser.'), 'That one I can’t do just yet.')
        self.assertEqual(talk.gentle("I don't have permission, but I can open Zen."), '')
        self.assertEqual(talk.gentle('Can I help you find it on YouTube instead?'), 'Can I help you find it on YouTube instead?')

    def test_it_says_what_it_can_do(self):
        for said in ['What can you do for me?', 'what can you do', 'Hey what can Leo do', 'what are your capabilities', 'tell me what you can do', 'suggest something', 'how can you help me']:
            self.assertTrue(talk.is_talk(said), said)
            self.assertRegex(talk.small_talk(said), 'open')
        for said in ['I am feeling tired', 'I’m so bored', 'cheer me up']:
            self.assertTrue(talk.FEELING.search(said), said)
        self.assertFalse(talk.FEELING.search('open notes'))

    def test_its_own_voice_is_removed(self):
        spoken = 'Delete the note Shopping? Say my name, then yes or no.'
        self.assertEqual(talk.without_echo('delete the note shopping, say my name then yes or no', spoken), '')
        self.assertEqual(talk.without_echo('then yes or no. Assistant, yes', spoken), 'Assistant, yes')
        self.assertEqual(talk.without_echo('Go ahead. Open notes', 'Go ahead.'), 'Open notes')
        self.assertEqual(talk.without_echo('Assistant, open notes', 'Notes is open. What would you like to do?'), 'Assistant, open notes')


if __name__ == '__main__':
    unittest.main()
