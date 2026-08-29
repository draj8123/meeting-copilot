from typing import List

from src.domain.entities.meeting import TranscriptSegment


class TranscriptManager:
    def __init__(self, max_context_words: int = 1200):
        self._segments: List[TranscriptSegment] = []
        self._max_context_words = max_context_words
        self._last_sent_index: int = 0

    def add_segment(self, speaker: str, text: str) -> TranscriptSegment:
        segment = TranscriptSegment(speaker=speaker, text=text.strip())
        self._segments.append(segment)
        return segment

    def has_new_content(self) -> bool:
        return len(self._segments) > self._last_sent_index

    def mark_context_sent(self) -> None:
        self._last_sent_index = len(self._segments)

    def get_context_window(self) -> str:
        parts: List[str] = []
        word_count = 0
        for seg in reversed(self._segments):
            words = len(seg.text.split())
            if word_count + words > self._max_context_words and word_count > 0:
                break
            parts.append(f"[{seg.speaker}]: {seg.text}")
            word_count += words
        return "\n".join(reversed(parts))

    def get_all_segments(self) -> List[TranscriptSegment]:
        return list(self._segments)

    def get_new_segments(self) -> str:
        new = self._segments[self._last_sent_index:]
        return "\n".join(f"[{seg.speaker}]: {seg.text}" for seg in new)

    def get_display_lines(self, limit: int = 12) -> List[str]:
        return [f"[{seg.speaker}]: {seg.text}" for seg in self._segments[-limit:]]
