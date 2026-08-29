import unittest
from src.domain.entities.meeting import MeetingSession

class TestMeetingSession(unittest.TestCase):
    def test_create_meeting_defaults(self):
        meeting = MeetingSession(id="test-meeting-123")
        self.assertEqual(meeting.id, "test-meeting-123")
        self.assertEqual(meeting.status, "active")
        self.assertEqual(meeting.persona_key, "csm")
        self.assertEqual(len(meeting.transcripts), 0)
        self.assertEqual(len(meeting.action_items), 0)
        self.assertEqual(len(meeting.suggestions), 0)

    def test_add_transcript_segment(self):
        meeting = MeetingSession(id="test-meeting-123")
        segment = meeting.add_transcript("Hello, this is a test transcription.", speaker="Agent")
        
        self.assertEqual(len(meeting.transcripts), 1)
        self.assertEqual(meeting.transcripts[0].text, "Hello, this is a test transcription.")
        self.assertEqual(meeting.transcripts[0].speaker, "Agent")
        self.assertEqual(segment.id, meeting.transcripts[0].id)

    def test_add_action_item(self):
        meeting = MeetingSession(id="test-meeting-123")
        item = meeting.add_action_item("Configure OAuth parameters", assignee="CSM")
        
        self.assertEqual(len(meeting.action_items), 1)
        self.assertEqual(meeting.action_items[0].description, "Configure OAuth parameters")
        self.assertEqual(meeting.action_items[0].assignee, "CSM")
        self.assertEqual(meeting.action_items[0].status, "pending")

    def test_add_copilot_suggestion(self):
        meeting = MeetingSession(id="test-meeting-123")
        suggestion = meeting.add_suggestion(
            suggestion_type="technical_solution",
            content="Use the OAuth2 token caching mechanism in Kong Gateway.",
            source_doc_links=["doc-ref-123"]
        )
        
        self.assertEqual(len(meeting.suggestions), 1)
        self.assertEqual(meeting.suggestions[0].suggestion_type, "technical_solution")
        self.assertEqual(meeting.suggestions[0].content, "Use the OAuth2 token caching mechanism in Kong Gateway.")
        self.assertEqual(meeting.suggestions[0].source_doc_links, ["doc-ref-123"])
