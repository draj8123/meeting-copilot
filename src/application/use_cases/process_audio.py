import time
from typing import Optional
from src.application.interfaces.memory_store import IMemoryStore
from src.application.interfaces.transcriber import ITranscriber
from src.domain.entities.meeting import MeetingSession

class ProcessAudioUseCase:
    def __init__(self, memory_store: IMemoryStore, transcriber: ITranscriber):
        self.memory_store = memory_store
        self.transcriber = transcriber

    def execute(self, meeting_id: str, audio_data: bytes, speaker: str = "Speaker") -> Optional[str]:
        """
        Receives binary audio data, transcribes it, and saves it in memory.
        """
        meeting = self.memory_store.get_meeting(meeting_id)
        if not meeting:
            # Auto-create if meeting is missing to keep Phase 1 simple
            meeting = MeetingSession(id=meeting_id)
            self.memory_store.save_meeting(meeting)

        # Transcribe raw audio data
        text = self.transcriber.transcribe(audio_data)
        if not text or not text.strip():
            return None

        # Add transcript segment
        meeting.add_transcript(text=text.strip(), speaker=speaker)
        self.memory_store.save_meeting(meeting)

        return text
