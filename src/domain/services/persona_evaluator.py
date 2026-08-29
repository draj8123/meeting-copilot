from src.domain.entities.persona import Persona
from src.domain.entities.meeting import MeetingSession

class PersonaEvaluator:
    @staticmethod
    def render_copilot_prompt(persona: Persona, meeting: MeetingSession, context_documents: list[str]) -> str:
        """
        Pure business logic to format the system instructions, meeting transcript,
        and retrieved context documents into a prompt context for the LLM.
        """
        # Format transcript memory
        transcript_lines = []
        for segment in meeting.transcripts[-15:]:  # Last 15 segments for short-term focus
            transcript_lines.append(f"[{segment.speaker}]: {segment.text}")
        transcript_text = "\n".join(transcript_lines)

        # Format retrieved knowledge context
        context_text = "\n\n".join([f"Reference Document:\n{doc}" for doc in context_documents])

        system_instruction = persona.system_prompt
        
        prompt = f"""
{system_instruction}

--- ENTERPRISE KNOWLEDGE CONTEXT ---
{context_text if context_documents else "No reference documents found for this topic."}

--- LIVE MEETING TRANSCRIPT (RECENT) ---
{transcript_text if transcript_text else "(No speech transcribed yet)"}

Based on the transcript and reference documentation, please provide:
1. Short-term answers / suggestions for the user.
2. Recommended discovery questions or follow-ups.
3. Key technical details or solutions.
4. Alerts for any commercial/delivery/support risks detected.
"""
        return prompt
