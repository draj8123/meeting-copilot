from abc import ABC, abstractmethod
from typing import Optional, List
from src.domain.entities.meeting import MeetingSession

class IMemoryStore(ABC):
    @abstractmethod
    def save_meeting(self, meeting: MeetingSession) -> None:
        """
        Persist active or completed meeting state.
        """
        pass

    @abstractmethod
    def get_meeting(self, meeting_id: str) -> Optional[MeetingSession]:
        """
        Retrieve meeting state by ID.
        """
        pass

    @abstractmethod
    def get_active_meetings(self) -> List[MeetingSession]:
        """
        List all active meetings.
        """
        pass

    @abstractmethod
    def clear_meeting(self, meeting_id: str) -> None:
        """
        Remove meeting from the active memory.
        """
        pass
