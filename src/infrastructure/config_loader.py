import os
import yaml
from typing import Dict, Any, Optional
from src.domain.entities.persona import Persona

class ConfigLoader:
    def __init__(self, config_dir: str = "config/app"):
        self.config_dir = config_dir
        self.config = self._load_yaml(os.path.join(config_dir, "config.yaml"))
        self.personas_raw = self._load_yaml(os.path.join(config_dir, "personas.yaml"))

    def _load_yaml(self, file_path: str) -> Dict[str, Any]:
        if not os.path.exists(file_path):
            return {}
        with open(file_path, "r") as f:
            return yaml.safe_load(f) or {}

    def get_server_config(self) -> Dict[str, Any]:
        return self.config.get("server", {"host": "0.0.0.0", "port": 8000, "log_level": "info"})

    def get_kong_config(self) -> Dict[str, Any]:
        # Allow environment variable override for dynamic configs in containers
        gateway_url = os.getenv("KONNECT_AI_GATEWAY_URL") or os.getenv("KONG_GATEWAY_URL") or self.config.get("kong", {}).get("gateway_url", "http://localhost:8000")
        completions_path = self.config.get("kong", {}).get("completions_path", "/v1/chat")
        embeddings_path = self.config.get("kong", {}).get("embeddings_path", "/v1/embeddings")
        default_model = self.config.get("kong", {}).get("default_model", "gemini-flash")
        api_key = os.getenv("KONNECT_API_KEY")
        
        return {
            "gateway_url": gateway_url,
            "completions_path": completions_path,
            "embeddings_path": embeddings_path,
            "default_model": default_model,
            "api_key": api_key
        }

    def get_vector_db_config(self) -> Dict[str, Any]:
        chroma_url = os.getenv("CHROMA_DB_URL") # Used if running remote/containerized ChromaDB
        chroma_path = self.config.get("vector_db", {}).get("chroma_db_path", "./data/chroma")
        embedding_model = self.config.get("vector_db", {}).get("embedding_model", "text-embedding-3-small")
        return {
            "chroma_url": chroma_url,
            "chroma_db_path": chroma_path,
            "embedding_model": embedding_model
        }

    def get_audio_config(self) -> Dict[str, Any]:
        return self.config.get("audio", {
            "chunk_size_bytes": 4096,
            "sample_rate": 16000,
            "channels": 1,
            "whisper_model_size": "base",
            "whisper_device": "cpu"
        })

    def get_personas(self) -> Dict[str, Persona]:
        personas = {}
        personas_data = self.personas_raw.get("personas", {})
        for key, val in personas_data.items():
            personas[key] = Persona(
                key=key,
                name=val.get("name", key.upper()),
                role_description=val.get("role_description", ""),
                system_prompt=val.get("system_prompt", ""),
                allowed_tools=val.get("allowed_tools", [])
            )
        return personas
