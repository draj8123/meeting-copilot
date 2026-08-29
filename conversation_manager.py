from typing import List, Dict
import time

class TranscriptSegment:
    def __init__(self, timestamp: str, speaker: str, text: str):
        self.timestamp = timestamp
        self.speaker = speaker
        self.text = text

class ConversationManager:
    def __init__(self, max_context_minutes: float = 8.0, avg_words_per_minute: float = 150.0):
        self.segments: List[TranscriptSegment] = []
        # Estimate max words we want to keep to prevent token bloat
        # 8 minutes * 150 words/min = ~1200 words
        self.max_context_words = int(max_context_minutes * avg_words_per_minute)

    def add_segment(self, timestamp: str, speaker: str, text: str) -> None:
        """
        Appends a new transcription segment to the rolling buffer.
        """
        self.segments.append(TranscriptSegment(timestamp, speaker, text))

    def get_recent_context(self) -> str:
        """
        Returns a formatted transcript string representing only the most recent context
        (capped by max words to keep token costs and API window small).
        """
        recent_text_parts = []
        word_count = 0
        
        # Traverse backward to collect recent lines up to the word count limit
        for seg in reversed(self.segments):
            segment_text = f"{seg.timestamp} [{seg.speaker}]: {seg.text}"
            words = len(seg.text.split())
            
            if word_count + words > self.max_context_words and word_count > 0:
                break
                
            recent_text_parts.append(segment_text)
            word_count += words

        # Reverse back to maintain chronological order
        return "\n".join(reversed(recent_text_parts))

    def get_display_lines(self, limit: int = 15) -> List[str]:
        """
        Gets the last N segments formatted for terminal rendering.
        """
        lines = []
        for seg in self.segments[-limit:]:
            lines.append(f"{seg.timestamp} [{seg.speaker}]: {seg.text}")
        return lines
