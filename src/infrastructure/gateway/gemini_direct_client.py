import os
from typing import List, Optional

from google import genai
from google.genai import types

from src.application.interfaces.llm_gateway import ILLMGateway


class GeminiDirectClient(ILLMGateway):
    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-1.5-flash"):
        self._api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self._api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set.")
        self._model = model
        self._client = genai.Client(api_key=self._api_key)

    async def generate_chat_completion(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        target_model = model or self._model
        try:
            if system_prompt:
                config = types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                    max_output_tokens=1024,
                )
            else:
                config = types.GenerateContentConfig(
                    temperature=0.2,
                    max_output_tokens=1024,
                )
            response = await self._client.aio.models.generate_content(
                model=target_model,
                contents=prompt,
                config=config,
            )
            return response.text or ""
        except Exception as e:
            return f"[Error: Gemini API call failed — {e}]"

    async def get_embeddings(self, text: str, model: Optional[str] = None) -> List[float]:
        embedding_model = model or "text-embedding-004"
        try:
            response = await self._client.aio.models.embed_content(
                model=embedding_model,
                contents=text,
            )
            return response.embeddings[0].values
        except Exception as e:
            return [0.0] * 768
