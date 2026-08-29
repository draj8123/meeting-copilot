import asyncio
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from src.application.interfaces.llm_gateway import ILLMGateway
from src.application.services.transcript_manager import TranscriptManager


@dataclass
class CopilotState:
    summary: str = ""
    discovery_questions: str = ""
    technical_risks: str = ""
    recommendations: str = ""
    action_items: str = ""
    last_updated: Optional[float] = None


@dataclass
class LiveAssistanceState:
    detected_question: str = ""
    answer: str = ""
    is_active: bool = False
    last_updated: Optional[float] = None


LIVE_ASSISTANCE_PROMPT = """You are a real-time answer engine supporting a Kong CSM or SE during a live customer meeting.

Analyze the transcript segments below.

STEP 1 — Detect if the customer asked a question. Look for:
• Direct questions: "What is...", "How does...", "Why...", "What's the difference..."
• Exploratory: "Can you explain...", "How would Kong...", "Is it possible to..."
• Implicit questions about Kong products, APIs, architecture, pricing, migration, or integration

STEP 2 — If a question IS detected:
• Restate the detected question as one clear sentence
• Answer it in 5–8 concise bullet points a Kong SE can speak aloud in under 30 seconds
• Be technically accurate: cite the correct Kong product (Gateway, Konnect, Mesh, Portal, plugins)

STEP 3 — If NO question is detected: respond with exactly the word NONE

RESPONSE FORMAT when a question is detected:
[QUESTION]
<the customer's question as one sentence>
[/QUESTION]

[ANSWER]
• <point>
• <point>
• <point>
[/ANSWER]

RESPONSE when no question detected: NONE"""


COPILOT_SYSTEM_PROMPT = """You are an elite enterprise AI meeting copilot embedded in live Kong sales and solutions engineering calls.

You receive two inputs on every call:
1. PREVIOUS STATE  — your last structured analysis (empty on the first call)
2. NEW TRANSCRIPT  — new speech captured since your last update

Your task: update ONLY the sections affected by new content. Carry all other sections forward verbatim.

Guidelines:
• Be concise and high-signal. Use bullet points starting with •.
• Discovery Questions: 3–5 specific, context-aware questions the CSM or SE should ask next.
• Technical Risks: flag integration risks, performance concerns, security issues, or churn signals. Write "• None detected" if clear.
• Recommendations: cite Kong products (Gateway, Konnect, Mesh, Portal) or best practices where relevant.
• Action Items: concrete tasks with owners if identifiable (e.g. "• SE to send Kong Konnect trial link — Owner: SE").

RESPONSE FORMAT — use these exact section markers, no deviation, no extra text outside them:

[SUMMARY]
<content>
[/SUMMARY]

[DISCOVERY_QUESTIONS]
<content>
[/DISCOVERY_QUESTIONS]

[TECHNICAL_RISKS]
<content>
[/TECHNICAL_RISKS]

[RECOMMENDATIONS]
<content>
[/RECOMMENDATIONS]

[ACTION_ITEMS]
<content>
[/ACTION_ITEMS]"""


class CopilotEngine:
    def __init__(
        self,
        transcript_manager: TranscriptManager,
        llm_gateway: ILLMGateway,
        system_prompt: str = COPILOT_SYSTEM_PROMPT,
        interval_seconds: float = 20.0,
        on_update: Optional[Callable[[], None]] = None,
    ):
        self._transcript = transcript_manager
        self._gateway = llm_gateway
        self._system_prompt = system_prompt
        self._interval = interval_seconds
        self._on_update = on_update

        self._state = CopilotState()
        self._assistance_state = LiveAssistanceState()
        self._is_fetching = False
        self._has_new_speech = False
        self._last_call_time = 0.0
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def notify_new_speech(self) -> None:
        with self._lock:
            self._has_new_speech = True

    def get_state(self) -> CopilotState:
        with self._lock:
            return CopilotState(
                summary=self._state.summary,
                discovery_questions=self._state.discovery_questions,
                technical_risks=self._state.technical_risks,
                recommendations=self._state.recommendations,
                action_items=self._state.action_items,
                last_updated=self._state.last_updated,
            )

    def get_assistance_state(self) -> LiveAssistanceState:
        with self._lock:
            return LiveAssistanceState(
                detected_question=self._assistance_state.detected_question,
                answer=self._assistance_state.answer,
                is_active=self._assistance_state.is_active,
                last_updated=self._assistance_state.last_updated,
            )

    def is_fetching(self) -> bool:
        with self._lock:
            return self._is_fetching

    def reset_assistance_state(self) -> None:
        with self._lock:
            self._assistance_state = LiveAssistanceState()

    def set_on_update(self, callback: Callable[[], None]) -> None:
        self._on_update = callback

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5.0)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            time.sleep(0.5)
            should_fire = False
            with self._lock:
                elapsed = time.time() - self._last_call_time
                if (
                    self._has_new_speech
                    and not self._is_fetching
                    and self._transcript.has_new_content()
                    and elapsed >= self._interval
                ):
                    should_fire = True
                    self._is_fetching = True
                    self._has_new_speech = False
                    self._last_call_time = time.time()

            if should_fire:
                new_segments = self._transcript.get_new_segments()
                self._transcript.mark_context_sent()
                # Summary + live assistance run in parallel; they share the same
                # new_segments snapshot but update independent state objects.
                threading.Thread(
                    target=self._dispatch_gateway_call,
                    args=(new_segments,),
                    daemon=True,
                ).start()
                threading.Thread(
                    target=self._dispatch_assistance_call,
                    args=(new_segments,),
                    daemon=True,
                ).start()

    def _dispatch_gateway_call(self, new_segments: str) -> None:
        loop = asyncio.new_event_loop()
        try:
            raw = loop.run_until_complete(self._call_gateway(new_segments))
        except Exception:
            raw = ""
        finally:
            loop.close()

        parsed = self._parse_sections(raw)
        with self._lock:
            for field, value in parsed.items():
                if value:
                    setattr(self._state, field, value)
            self._state.last_updated = time.time()
            self._is_fetching = False

        if self._on_update:
            self._on_update()

    def _parse_sections(self, response: str) -> dict:
        result = {}
        for field, tag in [
            ("summary",              "SUMMARY"),
            ("discovery_questions",  "DISCOVERY_QUESTIONS"),
            ("technical_risks",      "TECHNICAL_RISKS"),
            ("recommendations",      "RECOMMENDATIONS"),
            ("action_items",         "ACTION_ITEMS"),
        ]:
            match = re.search(rf"\[{tag}\](.*?)\[/{tag}\]", response, re.DOTALL)
            if match:
                result[field] = match.group(1).strip()
        return result

    def _dispatch_assistance_call(self, new_segments: str) -> None:
        loop = asyncio.new_event_loop()
        try:
            raw = loop.run_until_complete(self._call_assistance_gateway(new_segments))
        except Exception:
            raw = "NONE"
        finally:
            loop.close()

        raw = (raw or "").strip()

        # NONE → leave the last valid answer on screen untouched.
        if raw.upper() == "NONE" or not raw:
            return

        question, answer = self._parse_assistance_response(raw)

        # Partial parse (e.g. malformed markers) → also leave state untouched.
        if not question or not answer:
            return

        with self._lock:
            self._assistance_state.detected_question = question
            self._assistance_state.answer = answer
            self._assistance_state.last_updated = time.time()
            self._assistance_state.is_active = True

        if self._on_update:
            self._on_update()

    def _parse_assistance_response(self, response: str):
        q = re.search(r"\[QUESTION\](.*?)\[/QUESTION\]", response, re.DOTALL)
        a = re.search(r"\[ANSWER\](.*?)\[/ANSWER\]",    response, re.DOTALL)
        return (
            q.group(1).strip() if q else "",
            a.group(1).strip() if a else "",
        )

    async def _call_assistance_gateway(self, new_segments: str) -> str:
        prompt = (
            f"NEW TRANSCRIPT SEGMENTS:\n{new_segments}\n\n"
            "Detect any customer question and provide a concise answer, or respond NONE."
        )
        return await self._gateway.generate_chat_completion(
            prompt=prompt,
            system_prompt=LIVE_ASSISTANCE_PROMPT,
        )

    async def _call_gateway(self, new_segments: str) -> str:
        state = self.get_state()

        if state.summary:
            previous = (
                f"[SUMMARY]\n{state.summary}\n[/SUMMARY]\n\n"
                f"[DISCOVERY_QUESTIONS]\n{state.discovery_questions}\n[/DISCOVERY_QUESTIONS]\n\n"
                f"[TECHNICAL_RISKS]\n{state.technical_risks}\n[/TECHNICAL_RISKS]\n\n"
                f"[RECOMMENDATIONS]\n{state.recommendations}\n[/RECOMMENDATIONS]\n\n"
                f"[ACTION_ITEMS]\n{state.action_items}\n[/ACTION_ITEMS]"
            )
        else:
            previous = "EMPTY — this is the first analysis."

        prompt = (
            f"PREVIOUS STATE:\n{previous}\n\n"
            f"NEW TRANSCRIPT SINCE LAST UPDATE:\n{new_segments}\n\n"
            "Update only the sections the new transcript affects. "
            "Return all five sections in the required format."
        )
        return await self._gateway.generate_chat_completion(
            prompt=prompt,
            system_prompt=self._system_prompt,
        )
