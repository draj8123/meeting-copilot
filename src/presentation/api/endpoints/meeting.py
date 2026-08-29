import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional
from src.presentation.dependencies import get_container, AppContainer
from src.domain.entities.meeting import MeetingSession

router = APIRouter(prefix="/meetings", tags=["meetings"])

# --- REQUEST / RESPONSE SCHEMAS ---

class StartMeetingRequest(BaseModel):
    meeting_id: Optional[str] = Field(default=None, description="Optional custom ID for the meeting.")
    persona: str = Field(default="csm", description="Initial persona (e.g., csm, se, ps, support, ae).")

class ChangePersonaRequest(BaseModel):
    persona: str = Field(..., description="Target persona (e.g., csm, se, ps, support, ae).")

class TranscriptSegmentResponse(BaseModel):
    id: str
    timestamp: float
    speaker: str
    text: str

class SuggestionResponse(BaseModel):
    id: str
    suggestion_type: str
    content: str
    source_doc_links: List[str]
    created_at: float

class MeetingStatusResponse(BaseModel):
    id: str
    status: str
    persona_key: str
    created_at: float
    transcripts: List[TranscriptSegmentResponse]
    suggestions: List[SuggestionResponse]

# --- ENDPOINTS ---

@router.post("", response_model=MeetingStatusResponse, status_code=status.HTTP_201_CREATED)
async def start_meeting(
    payload: StartMeetingRequest,
    container: AppContainer = Depends(get_container)
):
    meeting_id = payload.meeting_id or str(uuid.uuid4())
    persona_key = payload.persona.lower()

    if persona_key not in container.personas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Persona '{payload.persona}' is invalid. Options are: {list(container.personas.keys())}"
        )

    # Initialize a new meeting session
    meeting = MeetingSession(id=meeting_id, persona_key=persona_key)
    container.memory_store.save_meeting(meeting)

    return meeting

@router.get("/{meeting_id}", response_model=MeetingStatusResponse)
async def get_meeting_status(
    meeting_id: str,
    container: AppContainer = Depends(get_container)
):
    meeting = container.memory_store.get_meeting(meeting_id)
    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting session with ID '{meeting_id}' not found."
        )
    return meeting

@router.post("/{meeting_id}/persona", response_model=MeetingStatusResponse)
async def change_meeting_persona(
    meeting_id: str,
    payload: ChangePersonaRequest,
    container: AppContainer = Depends(get_container)
):
    meeting = container.memory_store.get_meeting(meeting_id)
    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting session with ID '{meeting_id}' not found."
        )

    persona_key = payload.persona.lower()
    if persona_key not in container.personas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Persona '{payload.persona}' is invalid. Options are: {list(container.personas.keys())}"
        )

    meeting.persona_key = persona_key
    container.memory_store.save_meeting(meeting)
    return meeting

@router.post("/{meeting_id}/hints", response_model=SuggestionResponse)
async def generate_copilot_hints(
    meeting_id: str,
    container: AppContainer = Depends(get_container)
):
    meeting = container.memory_store.get_meeting(meeting_id)
    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting session with ID '{meeting_id}' not found."
        )

    persona = container.personas[meeting.persona_key]
    
    suggestion = await container.generate_hints_use_case.execute(
        meeting_id=meeting_id,
        persona=persona
    )

    if not suggestion:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to generate suggestions. Ensure transcript is not empty."
        )

    return suggestion

@router.post("/{meeting_id}/summary")
async def finalize_and_summarize_meeting(
    meeting_id: str,
    container: AppContainer = Depends(get_container)
):
    meeting = container.memory_store.get_meeting(meeting_id)
    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting session with ID '{meeting_id}' not found."
        )

    persona = container.personas[meeting.persona_key]
    
    summary = await container.summarize_meeting_use_case.execute(
        meeting_id=meeting_id,
        persona=persona
    )
    
    return {
        "meeting_id": meeting_id,
        "status": "completed",
        "summary": summary
    }
