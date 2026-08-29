import os
from typing import Dict
from src.infrastructure.config_loader import ConfigLoader
from src.infrastructure.database.redis_memory import RedisMemoryStore
from src.infrastructure.database.chroma_adapter import ChromaAdapter
from src.infrastructure.gateway.kong_client import KongClient
from src.infrastructure.audio.whisper_local import WhisperTranscriber
from src.infrastructure.tools.tool_registry_impl import ToolRegistry
from src.infrastructure.tools.rag_search_tool import RAGSearchTool
from src.infrastructure.tools.external.placeholders import (
    JiraTool,
    SalesforceTool,
    GitHubTool,
    SlackTool,
    ConfluenceTool,
    MeetingMemoryTool
)
from src.application.use_cases.process_audio import ProcessAudioUseCase
from src.application.use_cases.generate_copilot_hints import GenerateCopilotHintsUseCase
from src.application.use_cases.summarize_meeting import SummarizeMeetingUseCase
from src.domain.entities.persona import Persona

class AppContainer:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(AppContainer, cls).__new__(cls, *args, **kwargs)
            cls._instance._initialized = False
        return cls._instance

    def initialize(self):
        if self._initialized:
            return
        
        # Load configuration
        self.config_loader = ConfigLoader()
        
        # Setup infrastructure adapters
        kong_conf = self.config_loader.get_kong_config()
        self.llm_gateway = KongClient(
            gateway_url=kong_conf["gateway_url"],
            completions_path=kong_conf["completions_path"],
            embeddings_path=kong_conf["embeddings_path"],
            default_model=kong_conf["default_model"],
            api_key=kong_conf.get("api_key")
        )

        # Conditional RAG/VectorDB setup
        disable_rag = os.getenv("DISABLE_RAG", "true").lower() == "true"
        if disable_rag:
            from src.application.interfaces.vector_db import IVectorDB
            class StubVectorDB(IVectorDB):
                async def add_documents(self, collection_name: str, documents: list[str], metadatas: list[dict], ids: list[str]) -> None:
                    pass
                async def query(self, collection_name: str, query_text: str, n_results: int = 3) -> list[str]:
                    return []
                async def delete_collection(self, collection_name: str) -> None:
                    pass
            self.vector_db = StubVectorDB()
        else:
            vdb_conf = self.config_loader.get_vector_db_config()
            self.vector_db = ChromaAdapter(
                llm_gateway=self.llm_gateway,
                chroma_url=vdb_conf["chroma_url"],
                chroma_db_path=vdb_conf["chroma_db_path"]
            )

        # Setup memory state (Redis with local fallback)
        redis_host = os.getenv("REDIS_HOST")  # Default to None if not explicitly configured to avoid connection attempts
        redis_port = int(os.getenv("REDIS_PORT", 6379))
        self.memory_store = RedisMemoryStore(host=redis_host, port=redis_port)

        # Setup local transcription
        audio_conf = self.config_loader.get_audio_config()
        self.transcriber = WhisperTranscriber(
            model_size=audio_conf["whisper_model_size"],
            device=audio_conf["whisper_device"]
        )

        # Setup Tool Registry and register tools
        self.tool_registry = ToolRegistry()
        self.tool_registry.register_tool(RAGSearchTool(vector_db=self.vector_db))
        self.tool_registry.register_tool(JiraTool())
        self.tool_registry.register_tool(SalesforceTool())
        self.tool_registry.register_tool(GitHubTool())
        self.tool_registry.register_tool(SlackTool())
        self.tool_registry.register_tool(ConfluenceTool())
        self.tool_registry.register_tool(MeetingMemoryTool())

        # Load personas
        self.personas: Dict[str, Persona] = self.config_loader.get_personas()

        # Instantiate Use Cases
        self.process_audio_use_case = ProcessAudioUseCase(
            memory_store=self.memory_store,
            transcriber=self.transcriber
        )
        self.generate_hints_use_case = GenerateCopilotHintsUseCase(
            memory_store=self.memory_store,
            vector_db=self.vector_db,
            llm_gateway=self.llm_gateway
        )
        self.summarize_meeting_use_case = SummarizeMeetingUseCase(
            memory_store=self.memory_store,
            llm_gateway=self.llm_gateway
        )

        self._initialized = True

# Helper dependency to retrieve container instance
def get_container() -> AppContainer:
    container = AppContainer()
    container.initialize()
    return container
