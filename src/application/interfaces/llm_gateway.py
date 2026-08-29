from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

class ILLMGateway(ABC):
    @abstractmethod
    async def generate_chat_completion(self, prompt: str, system_prompt: Optional[str] = None, model: Optional[str] = None) -> str:
        """
        Request chat completion from Kong AI Gateway.
        """
        pass

    @abstractmethod
    async def get_embeddings(self, text: str, model: Optional[str] = None) -> List[float]:
        """
        Request text embedding vector from Kong AI Gateway.
        """
        pass
