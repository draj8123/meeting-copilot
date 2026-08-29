from typing import Optional
from src.application.interfaces.memory_store import IMemoryStore
from src.application.interfaces.llm_gateway import ILLMGateway
from src.domain.entities.persona import Persona

class SummarizeMeetingUseCase:
    def __init__(self, memory_store: IMemoryStore, llm_gateway: ILLMGateway):
        self.memory_store = memory_store
        self.llm_gateway = llm_gateway

    async def execute(self, meeting_id: str, persona: Persona) -> Optional[str]:
        """
        Generates meeting summary and updates meeting session state to completed.
        """
        meeting = self.memory_store.get_meeting(meeting_id)
        if not meeting:
            return None

        # Build full transcript text
        full_transcript = "\n".join([f"[{seg.speaker}]: {seg.text}" for seg in meeting.transcripts])
        if not full_transcript:
            return "No transcript recorded."

        prompt = f"""
You are the {persona.name} copilot. Please provide a formal summary of the following customer meeting transcript.

--- FULL TRANSCRIPT ---
{full_transcript}

Provide:
1. Executive Summary (2-3 sentences)
2. Crucial Points Discussed
3. Explicit Action Items (with estimated owner if identifiable)
4. Key Risks or Next Steps
"""

        # Call Kong AI Gateway
        summary = await self.llm_gateway.generate_chat_completion(
            prompt=prompt,
            system_prompt="You are a professional secretary summarizing meetings."
        )

        meeting.status = "completed"
        self.memory_store.save_meeting(meeting)

        return summary
