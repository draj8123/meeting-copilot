from typing import List, Dict, Any, Optional
import httpx
from src.application.interfaces.llm_gateway import ILLMGateway
from src.infrastructure.logger import get_logger

logger = get_logger("KongClient")

class KongClient(ILLMGateway):
    def __init__(self, gateway_url: str, completions_path: str = "/v1/chat", embeddings_path: str = "/v1/embeddings", default_model: str = "gemini-flash", api_key: Optional[str] = None):
        self.gateway_url = gateway_url.rstrip("/")
        self.completions_url = f"{self.gateway_url}{completions_path}"
        self.embeddings_url = f"{self.gateway_url}{embeddings_path}"
        self.default_model = default_model
        self.api_key = api_key
        logger.info(f"Initialized Kong AI Gateway client. Targets: completions={self.completions_url}, embeddings={self.embeddings_url}")

    async def generate_chat_completion(self, prompt: str, system_prompt: Optional[str] = None, model: Optional[str] = None) -> str:
        """
        Routes the LLM chat request through Kong AI Gateway using a standardized Chat Schema.
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        # Base payload conforming to standard LLM request formats proxyable by Kong
        payload = {
            "messages": messages,
            "max_tokens": 1024,
            "temperature": 0.2
        }

        # Build headers
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            async with httpx.AsyncClient() as client:
                logger.info(f"Sending completion request to Kong Gateway: {self.completions_url}")
                response = await client.post(
                    self.completions_url,
                    json=payload,
                    headers=headers,
                    timeout=30.0
                )
                
                # Check for bad responses
                if response.status_code != 200:
                    logger.error(f"Kong Gateway returned status {response.status_code}: {response.text}")
                    return f"[Error: Kong AI Gateway returned HTTP {response.status_code}. Details: {response.text[:200]}]"
                
                res_data = response.json()
                
                # Parse standard Chat Completion response
                choices = res_data.get("choices", [])
                if choices:
                    content = choices[0].get("message", {}).get("content", "")
                    return content
                
                # Fallback check for direct text output or raw mapping
                return res_data.get("output", {}).get("choices", [{}])[0].get("message", {}).get("content", str(res_data))

        except httpx.RequestError as exc:
            logger.error(f"An error occurred while requesting Kong Gateway: {exc}")
            return f"[Connection Error: Unable to reach Kong AI Gateway at {self.gateway_url}]"
        except Exception as e:
            logger.error(f"Unexpected completion parsing failure: {e}")
            return f"[Error: Failed to process gateway response: {str(e)}]"

    async def get_embeddings(self, text: str, model: Optional[str] = None) -> List[float]:
        """
        Request embedding vector from Kong AI Gateway embeddings route.
        """
        payload = {
            "input": text
        }

        # Build headers
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.embeddings_url,
                    json=payload,
                    headers=headers,
                    timeout=10.0
                )
                
                if response.status_code != 200:
                    logger.error(f"Kong Gateway embeddings endpoint returned status {response.status_code}: {response.text}")
                    # Return zero vector fallback to avoid breaking RAG pipelines during testing
                    return [0.0] * 1536
                
                res_data = response.json()
                
                # Standard embedding format: data[0].embedding
                data_list = res_data.get("data", [])
                if data_list:
                    return data_list[0].get("embedding", [0.0] * 1536)
                
                # Fallback parse
                return res_data.get("embedding", [0.0] * 1536)

        except Exception as e:
            logger.error(f"Error fetching embeddings from Kong Gateway: {e}")
            # Standard OpenAI small embeddings size is 1536
            return [0.0] * 1536
