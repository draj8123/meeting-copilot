import os
import sys
import httpx
from abc import ABC, abstractmethod
from typing import Optional

class AICopilotClient(ABC):
    @abstractmethod
    async def generate_suggestions(self, transcript_context: str) -> str:
        """
        Send the accumulated transcript context to the AI model and return suggestions.
        """
        pass

class GeminiCopilotClient(AICopilotClient):
    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-1.5-flash"):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.model = model
        
        if not self.api_key:
            print("Warning: GEMINI_API_KEY environment variable not set. Gemini client will fail requests.", file=sys.stderr)

    async def generate_suggestions(self, transcript_context: str) -> str:
        if not self.api_key:
            return "[Error: GEMINI_API_KEY is not configured.]"

        # Direct Gemini API Endpoint
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        
        system_instruction = """
You are an elite enterprise meeting copilot. 
Analyze the live customer meeting transcript segment and generate a structured copilot update.

Your response MUST follow this exact markdown format:

========================================
🤖 AI COPILOT
========================================

Meeting Summary
- Provide one or two brief, high-density bullet points describing the discussion so far.

Suggested Discovery Questions
- Provide 3 to 5 questions the Customer Success Manager (CSM) or Solutions Engineer (SE) should ask next based on gaps in the current conversation.

Technical Risks
- Provide any potential risks, blockers, or churn signals mentioned during the discussion. (Write "None detected" if none).

Recommendations
- Provide best practices or recommendations (specifically citing Kong or general architecture if relevant) based on the discussion.

Action Items
- Provide a list of actionable tasks that should be captured before the meeting ends. (Include owners if identifiable).
"""

        # Formulate Gemini Payload
        prompt = f"{system_instruction}\n\n--- LIVE TRANSCRIPT CONTEXT ---\n{transcript_context}"
        payload = {
            "contents": [{
                "parts": [{
                    "text": prompt
                }]
            }],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 1024
            }
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=20.0
                )
                
                if response.status_code != 200:
                    return f"[Error: Gemini API returned HTTP {response.status_code}\nDetails: {response.text[:200]}]"
                
                res_data = response.json()
                
                # Extract text response from Gemini's nested response structure
                candidates = res_data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts:
                        return parts[0].get("text", "").strip()
                
                return f"[Error: Unexpected response format from Gemini API: {str(res_data)[:200]}]"

        except httpx.RequestError as e:
            return f"[Connection Error: Unable to connect to Gemini API: {str(e)}]"
        except Exception as e:
            return f"[Error: {str(e)}]"
