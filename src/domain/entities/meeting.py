from dataclasses import dataclass, field
from typing import List, Optional
import time
import uuid

@dataclass
class TranscriptSegment:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    speaker: str = "Unknown"
    text: str = ""

@dataclass
class ActionItem:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    description: str = ""
    assignee: Optional[str] = None
    status: str = "pending"  # "pending", "completed"

@dataclass
class CopilotSuggestion:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    suggestion_type: str = "general"  # "discovery_question", "technical_solution", "risk_alert"
    content: str = ""
    source_doc_links: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

@dataclass
class MeetingSession:
    id: str
    status: str = "active"  # "active", "completed"
    transcripts: List[TranscriptSegment] = field(default_factory=list)
    action_items: List[ActionItem] = field(default_factory=list)
    suggestions: List[CopilotSuggestion] = field(default_factory=list)
    persona_key: str = "csm"
    created_at: float = field(default_factory=time.time)

    def add_transcript(self, text: str, speaker: str = "Unknown") -> TranscriptSegment:
        segment = TranscriptSegment(speaker=speaker, text=text)
        self.transcripts.append(segment)
        return segment

    def add_action_item(self, description: str, assignee: Optional[str] = None) -> ActionItem:
        item = ActionItem(description=description, assignee=assignee)
        self.action_items.append(item)
        return item

    def add_suggestion(self, suggestion_type: str, content: str, source_doc_links: List[str] = None) -> CopilotSuggestion:
        suggestion = CopilotSuggestion(
            suggestion_type=suggestion_type,
            content=content,
            source_doc_links=source_doc_links or []
        )
        self.suggestions.append(suggestion)
        return suggestion
