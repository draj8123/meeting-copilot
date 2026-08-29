"""
MeetingStore — persists all meeting artifacts to disk in a structured layout
designed for later RAG indexing and meeting memory retrieval.

Directory layout per session:
    meetings/YYYY-MM-DD_HH-MM_<name>/
        live_transcript.txt       — appended as each phrase is transcribed
        summary.md                — overwritten on every AI update
        discovery_questions.md    — overwritten on every AI update
        technical_risks.md        — overwritten on every AI update
        recommendations.md        — overwritten on every AI update
        action_items.md           — overwritten on every AI update
        meeting.json              — created on open(), finalised on close()
        final_report.md           — written once on close()
"""

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, List, Optional

if TYPE_CHECKING:
    from src.application.services.copilot_engine import CopilotState
    from src.application.services.transcript_manager import TranscriptManager


def _short_id() -> str:
    return uuid.uuid4().hex[:8]


def _fmt_duration(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m}m {s:02d}s"


class MeetingStore:
    """
    Thread-safe persistence layer for a single meeting session.

    Intended usage
    --------------
    store = MeetingStore(base_dir="meetings", meeting_name="acme-kickoff")
    store.open(model="gemini-3.1-flash-lite", persona="CSM/SE")

    # called from main thread after each Whisper phrase:
    store.append_transcript(speaker, text)

    # called from copilot background thread after each AI update:
    store.update_copilot(state)

    # called in finally block after the Live context closes:
    store.close(transcript_manager, state)
    """

    def __init__(self, base_dir: str = "meetings", meeting_name: str = "") -> None:
        self._base = Path(base_dir)
        self._meeting_name = meeting_name.strip() or _short_id()
        self._session_dir: Optional[Path] = None
        self._start_dt: Optional[datetime] = None
        self._model: str = ""
        self._persona: str = ""
        self._segment_count: int = 0
        self._update_count: int = 0
        self._lock = threading.Lock()

    # ── Public API ────────────────────────────────────────────────────────────

    @property
    def session_dir(self) -> Optional[Path]:
        return self._session_dir

    def open(self, model: str, persona: str) -> None:
        """Create the session directory and write the initial meeting.json."""
        self._start_dt = datetime.now()
        self._model = model
        self._persona = persona

        folder = self._start_dt.strftime("%Y-%m-%d_%H-%M") + "_" + self._meeting_name
        self._session_dir = self._base / folder
        self._session_dir.mkdir(parents=True, exist_ok=True)

        self._write_meeting_json(end_dt=None)

    def append_transcript(self, speaker: str, text: str) -> None:
        """Append one transcribed phrase to live_transcript.txt."""
        if not self._session_dir:
            return
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] [{speaker}]: {text}\n"
        with open(self._session_dir / "live_transcript.txt", "a", encoding="utf-8") as f:
            f.write(line)
        with self._lock:
            self._segment_count += 1

    def update_copilot(self, state: "CopilotState") -> None:
        """Overwrite all section markdown files with the latest AI state."""
        if not self._session_dir:
            return
        with self._lock:
            self._update_count += 1

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        self._write_section_md("summary.md",             "Meeting Summary",        state.summary,              now)
        self._write_section_md("discovery_questions.md", "Discovery Questions",    state.discovery_questions,  now)
        self._write_section_md("technical_risks.md",     "Technical Risks",        state.technical_risks,      now)
        self._write_section_md("recommendations.md",     "Recommendations",        state.recommendations,      now)
        self._write_section_md("action_items.md",        "Action Items",           state.action_items,         now)

    def close(
        self,
        transcript_manager: "TranscriptManager",
        state: "CopilotState",
    ) -> None:
        """Finalise meeting.json and write final_report.md."""
        if not self._session_dir:
            return
        end_dt = datetime.now()
        self._write_meeting_json(end_dt=end_dt)
        self._write_final_report(transcript_manager, state, end_dt)

    # ── Internal writers ──────────────────────────────────────────────────────

    def _write_section_md(self, filename: str, title: str, content: str, updated: str) -> None:
        body = content.strip() if content.strip() else "*No information captured yet.*"
        text = f"# {title}\n\n*Last updated: {updated}*\n\n{body}\n"
        (self._session_dir / filename).write_text(text, encoding="utf-8")

    def _write_meeting_json(self, end_dt: Optional[datetime]) -> None:
        assert self._start_dt and self._session_dir

        duration_secs: Optional[float] = None
        duration_fmt: Optional[str] = None
        if end_dt:
            duration_secs = (end_dt - self._start_dt).total_seconds()
            duration_fmt = _fmt_duration(duration_secs)

        with self._lock:
            seg_count = self._segment_count
            upd_count = self._update_count

        data = {
            "id":                  self._session_dir.name,
            "meeting_name":        self._meeting_name,
            "session_dir":         str(self._session_dir),
            "start_time":          self._start_dt.isoformat(),
            "end_time":            end_dt.isoformat() if end_dt else None,
            "duration_seconds":    round(duration_secs, 1) if duration_secs else None,
            "duration_formatted":  duration_fmt,
            "persona":             self._persona,
            "model":               self._model,
            "transcript_segments": seg_count,
            "copilot_updates":     upd_count,
            # ── RAG index hints ──────────────────────────────────────────────
            # These fields help a future RAG loader discover and filter meetings
            # without reading the full transcript.
            "artifacts": {
                "live_transcript":     "live_transcript.txt",
                "summary":             "summary.md",
                "discovery_questions": "discovery_questions.md",
                "technical_risks":     "technical_risks.md",
                "recommendations":     "recommendations.md",
                "action_items":        "action_items.md",
                "final_report":        "final_report.md",
            },
        }
        (self._session_dir / "meeting.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def _write_final_report(
        self,
        transcript_manager: "TranscriptManager",
        state: "CopilotState",
        end_dt: datetime,
    ) -> None:
        assert self._start_dt and self._session_dir

        duration_secs = (end_dt - self._start_dt).total_seconds()
        segments = transcript_manager.get_all_segments()

        lines: List[str] = []

        # ── Cover ─────────────────────────────────────────────────────────────
        lines += [
            "# Meeting Report",
            "",
            f"| Field | Value |",
            f"|---|---|",
            f"| **Date** | {self._start_dt.strftime('%Y-%m-%d')} |",
            f"| **Start** | {self._start_dt.strftime('%H:%M:%S')} |",
            f"| **End** | {end_dt.strftime('%H:%M:%S')} |",
            f"| **Duration** | {_fmt_duration(duration_secs)} |",
            f"| **Model** | {self._model} |",
            f"| **Persona** | {self._persona} |",
            f"| **Transcript segments** | {len(segments)} |",
            f"| **AI updates** | {self._update_count} |",
            "",
            "---",
            "",
        ]

        # ── AI sections ───────────────────────────────────────────────────────
        def _section(heading: str, content: str, fallback: str = "*Not captured.*") -> List[str]:
            body = content.strip() if content.strip() else fallback
            return ["## " + heading, "", body, "", "---", ""]

        lines += _section("Executive Summary",    state.summary)
        lines += _section("Technical Risks",      state.technical_risks,     "*None detected.*")
        lines += _section("AI Recommendations",   state.recommendations)
        lines += _section("Discovery Questions",  state.discovery_questions)
        lines += _section("Action Items",         state.action_items)

        # ── Key Discussion Points (compact transcript bullets) ─────────────────
        lines += ["## Key Discussion Points", ""]
        if segments:
            for seg in segments:
                lines.append(f"- **[{seg.speaker}]** {seg.text}")
        else:
            lines.append("*No speech captured.*")
        lines += ["", "---", ""]

        # ── Complete Transcript (timestamped) ─────────────────────────────────
        lines += ["## Complete Transcript", ""]
        if segments:
            lines.append("```")
            for seg in segments:
                ts = datetime.fromtimestamp(seg.timestamp).strftime("%H:%M:%S")
                lines.append(f"[{ts}] [{seg.speaker}]: {seg.text}")
            lines.append("```")
        else:
            lines.append("*No speech captured.*")
        lines.append("")

        (self._session_dir / "final_report.md").write_text(
            "\n".join(lines), encoding="utf-8"
        )
