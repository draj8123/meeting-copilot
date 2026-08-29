import logging
import os
from typing import List, Optional

import httpx

from src.application.interfaces.llm_gateway import ILLMGateway

logger = logging.getLogger(__name__)

_DEFAULT_BASE_URL = "https://konnectit.konghq.com/chat/completions"
_X_MODEL_HEADER = "it-gcp-gemini-3.1-flash-lite"


class KongGatewayClient(ILLMGateway):
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "gemini-3.1-flash-lite",
    ):
        self._api_key = api_key or os.getenv("AI_GATEWAY_API_KEY")
        if not self._api_key:
            raise ValueError("AI_GATEWAY_API_KEY environment variable is not set.")
        self._base_url = base_url or os.getenv("AI_GATEWAY_BASE_URL", _DEFAULT_BASE_URL)
        self._model = model
        self._headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "apikey": self._api_key,
            "x-model": _X_MODEL_HEADER,
        }

    async def generate_chat_completion(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model or self._model,
            "messages": messages,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self._base_url,
                    headers=self._headers,
                    json=payload,
                )
            if response.status_code != 200:
                logger.error(
                    "AI Gateway HTTP %d: %s",
                    response.status_code,
                    response.text[:500],
                )
                return f"[Error: AI Gateway returned HTTP {response.status_code}]"

            return response.json()["choices"][0]["message"]["content"] or ""

        except httpx.RequestError as e:
            logger.error("AI Gateway connection error: %s", e)
            return f"[Error: Could not reach AI Gateway — {e}]"
        except (KeyError, IndexError) as e:
            logger.error("Unexpected AI Gateway response format: %s", e)
            return f"[Error: Unexpected response format — {e}]"
        except Exception as e:
            logger.error("AI Gateway request failed: %s", e)
            return f"[Error: AI Gateway request failed — {e}]"

    async def get_embeddings(self, text: str, model: Optional[str] = None) -> List[float]:
        logger.warning("Embeddings not supported by the configured AI Gateway endpoint.")
        return [0.0] * 1536
