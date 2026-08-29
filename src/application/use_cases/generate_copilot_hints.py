from typing import Optional, List
from src.application.interfaces.memory_store import IMemoryStore
from src.application.interfaces.vector_db import IVectorDB
from src.application.interfaces.llm_gateway import ILLMGateway
from src.domain.entities.persona import Persona
from src.domain.services.persona_evaluator import PersonaEvaluator
from src.domain.entities.meeting import CopilotSuggestion

class GenerateCopilotHintsUseCase:
    def __init__(
        self,
        memory_store: IMemoryStore,
        vector_db: IVectorDB,
        llm_gateway: ILLMGateway
    ):
        self.memory_store = memory_store
        self.vector_db = vector_db
        self.llm_gateway = llm_gateway

    async def execute(
        self,
        meeting_id: str,
        persona: Persona,
        collection_name: str = "enterprise_docs"
    ) -> Optional[CopilotSuggestion]:
        """
        Gathers context, calls RAG search, formats the prompt using Persona rules,
        routes request to Kong AI Gateway, and returns the copilot suggestion.
        """
        meeting = self.memory_store.get_meeting(meeting_id)
        if not meeting:
            return None

        # Build retrieval query from the last few sentences of transcription
        recent_text_list = [seg.text for seg in meeting.transcripts[-3:]]
        query_text = " ".join(recent_text_list).strip()

        context_documents: List[str] = []
        if query_text:
            try:
                # Query ChromaDB (or any vector DB adapter)
                context_documents = await self.vector_db.query(
                    collection_name=collection_name,
                    query_text=query_text,
                    n_results=3
                )
            except Exception:
                # Fallback to empty context if DB is not populated/reachable
                context_documents = []

        # Generate prompt using pure Domain service
        prompt = PersonaEvaluator.render_copilot_prompt(
            persona=persona,
            meeting=meeting,
            context_documents=context_documents
        )

        # Send request to Kong AI Gateway (provider-agnostic)
        response_text = await self.llm_gateway.generate_chat_completion(
            prompt=prompt,
            system_prompt=f"You are operating under the {persona.name} persona."
        )

        # Classify suggestion type based on persona or keywords (default to general)
        suggestion_type = "general"
        if "risk" in response_text.lower():
            suggestion_type = "risk_alert"
        elif "question" in response_text.lower():
            suggestion_type = "discovery_question"
        elif "solution" in response_text.lower():
            suggestion_type = "technical_solution"

        # Record suggestion
        suggestion = meeting.add_suggestion(
            suggestion_type=suggestion_type,
            content=response_text
        )
        self.memory_store.save_meeting(meeting)

        return suggestion
