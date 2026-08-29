import json
from dataclasses import asdict
from typing import Dict, List, Optional
import redis
from src.application.interfaces.memory_store import IMemoryStore
from src.domain.entities.meeting import MeetingSession, TranscriptSegment, ActionItem, CopilotSuggestion
from src.infrastructure.logger import get_logger

logger = get_logger("RedisMemoryStore")

class RedisMemoryStore(IMemoryStore):
    def __init__(self, host: Optional[str] = None, port: int = 6379, db: int = 0):
        self.host = host
        self.port = port
        self.db = db
        self._fallback_store: Dict[str, MeetingSession] = {}
        self.use_redis = False

        if not host:
            logger.info("No Redis host configured. Using in-memory session storage.")
            return

        try:
            logger.info(f"Connecting to Redis at {host}:{port}...")
            self.redis_client = redis.Redis(
                host=host,
                port=port,
                db=db,
                socket_connect_timeout=2.0,
                decode_responses=True
            )
            # Test connection
            self.redis_client.ping()
            self.use_redis = True
            logger.info("Successfully connected to Redis. Multi-node session state enabled.")
        except Exception as e:
            logger.warning(f"Failed to connect to Redis: {e}. Falling back to in-memory local dict storage.")

    def _serialize_meeting(self, meeting: MeetingSession) -> str:
        return json.dumps(asdict(meeting))

    def _deserialize_meeting(self, data_str: str) -> MeetingSession:
        data = json.loads(data_str)
        meeting = MeetingSession(
            id=data["id"],
            status=data["status"],
            persona_key=data.get("persona_key", "csm"),
            created_at=data["created_at"]
        )
        
        # Hydrate transcripts
        for item in data.get("transcripts", []):
            meeting.transcripts.append(TranscriptSegment(
                id=item["id"],
                timestamp=item["timestamp"],
                speaker=item["speaker"],
                text=item["text"]
            ))
            
        # Hydrate action items
        for item in data.get("action_items", []):
            meeting.action_items.append(ActionItem(
                id=item["id"],
                description=item["description"],
                assignee=item["assignee"],
                status=item["status"]
            ))
            
        # Hydrate suggestions
        for item in data.get("suggestions", []):
            meeting.suggestions.append(CopilotSuggestion(
                id=item["id"],
                suggestion_type=item["suggestion_type"],
                content=item["content"],
                source_doc_links=item["source_doc_links"],
                created_at=item["created_at"]
            ))
            
        return meeting

    def save_meeting(self, meeting: MeetingSession) -> None:
        if self.use_redis:
            try:
                serialized = self._serialize_meeting(meeting)
                self.redis_client.set(f"meeting:{meeting.id}", serialized)
                # Keep sessions alive in Redis for 24 hours
                self.redis_client.expire(f"meeting:{meeting.id}", 86400)
            except Exception as e:
                logger.error(f"Redis write error, falling back to local memory: {e}")
                self._fallback_store[meeting.id] = meeting
        else:
            self._fallback_store[meeting.id] = meeting

    def get_meeting(self, meeting_id: str) -> Optional[MeetingSession]:
        if self.use_redis:
            try:
                data_str = self.redis_client.get(f"meeting:{meeting_id}")
                if data_str:
                    return self._deserialize_meeting(data_str)
            except Exception as e:
                logger.error(f"Redis read error, checking local memory: {e}")
                return self._fallback_store.get(meeting_id)
            return None
        return self._fallback_store.get(meeting_id)

    def get_active_meetings(self) -> List[MeetingSession]:
        meetings = []
        if self.use_redis:
            try:
                keys = self.redis_client.keys("meeting:*")
                for key in keys:
                    data_str = self.redis_client.get(key)
                    if data_str:
                        m = self._deserialize_meeting(data_str)
                        if m.status == "active":
                            meetings.append(m)
            except Exception as e:
                logger.error(f"Redis get keys error, returning local active meetings: {e}")
                return [m for m in self._fallback_store.values() if m.status == "active"]
        else:
            meetings = [m for m in self._fallback_store.values() if m.status == "active"]
        return meetings

    def clear_meeting(self, meeting_id: str) -> None:
        if self.use_redis:
            try:
                self.redis_client.delete(f"meeting:{meeting_id}")
            except Exception as e:
                logger.error(f"Redis delete error: {e}")
        
        if meeting_id in self._fallback_store:
            del self._fallback_store[meeting_id]
