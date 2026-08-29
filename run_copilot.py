#!/usr/bin/env python3
"""
Enterprise AI Meeting Copilot — entry point.

Usage:
    python run_copilot.py [options]

Requires:
    AI_GATEWAY_API_KEY and AI_GATEWAY_BASE_URL environment variables.
"""

import argparse
import queue
import sys
import threading
import time
from typing import List, Optional

from faster_whisper import WhisperModel
from rich import box
from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.application.services.copilot_engine import CopilotEngine, CopilotState, LiveAssistanceState
from src.application.services.transcript_manager import TranscriptManager
from src.application.services.vad_accumulator import VadAccumulator
from src.infrastructure.audio.mic_capture import DeviceRole, MicrophoneCapture
from src.infrastructure.gateway.kong_gateway_client import KongGatewayClient
from src.infrastructure.persistence.meeting_store import MeetingStore


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_duration(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _section_body(content: str, empty: str = "Gathering information...") -> Text:
    t = Text(overflow="fold")
    if not content:
        t.append(f"  {empty}", style="dim italic")
        return t
    for line in content.splitlines():
        line = line.strip()
        if line:
            t.append(f"  {line}\n", style="white")
    return t


def _risk_color(content: str) -> str:
    if not content or "none detected" in content.lower():
        return "green"
    return "red"


# ── Panel builders ────────────────────────────────────────────────────────────

def _header_panel(duration: str, status: str, fetching: bool) -> Panel:
    grid = Table.grid(expand=True)
    grid.add_column(ratio=2)
    grid.add_column(ratio=1, justify="center")
    grid.add_column(ratio=2, justify="right")

    indicator = "  [bold yellow]⟳ AI Updating[/bold yellow]" if fetching else ""
    grid.add_row(
        "[bold bright_blue]🎙  Enterprise AI Meeting Copilot[/bold bright_blue]",
        f"[bold white]⏱  {duration}[/bold white]",
        f"[dim]{status}[/dim]{indicator}",
    )
    return Panel(grid, border_style="bright_blue", padding=(0, 1))


def _transcript_panel(lines: List[str]) -> Panel:
    body = Text(overflow="fold")
    if lines:
        for line in lines:
            body.append(f"  {line}\n", style="white")
    else:
        body.append("  Listening for speech...", style="dim italic")
    return Panel(
        body,
        title="[bold white]🎙  LIVE TRANSCRIPT[/bold white]",
        border_style="blue",
        padding=(0, 1),
    )


def _section_panel(icon: str, title: str, content: str, color: str, empty: str = "Gathering...") -> Panel:
    return Panel(
        _section_body(content, empty),
        title=f"[bold {color}]{icon}  {title}[/bold {color}]",
        border_style=color,
        padding=(0, 1),
    )


def _assistance_panel(state: LiveAssistanceState) -> Panel:
    body = Text(overflow="fold")
    body.append("  Detected Question\n", style="bold yellow")
    body.append(f"  {state.detected_question}\n\n", style="bold white")
    body.append("  Suggested Answer\n", style="bold green")
    for line in state.answer.splitlines():
        stripped = line.strip()
        if stripped:
            body.append(f"  {stripped}\n", style="white")
    return Panel(
        body,
        title="[bold yellow]🎯  LIVE AI ASSISTANCE[/bold yellow]",
        border_style="yellow",
        padding=(0, 1),
    )


def _footer_panel(status: str, last_updated: Optional[float]) -> Panel:
    t = Text()
    t.append(f"  {status}", style="dim")
    if last_updated:
        elapsed = int(time.time() - last_updated)
        t.append(f"  │  AI last updated {elapsed}s ago", style="dim")
    t.append("  │  Ctrl+C to stop", style="dim italic")
    return Panel(t, border_style="bright_blue", padding=(0, 1))


# ── Layout assembly ───────────────────────────────────────────────────────────

def _build_layout(
    transcript_manager: TranscriptManager,
    copilot_engine: CopilotEngine,
    start_time: float,
    status: str,
) -> Layout:
    duration = _fmt_duration(time.time() - start_time)
    fetching = copilot_engine.is_fetching()
    state: CopilotState = copilot_engine.get_state()
    assistance: LiveAssistanceState = copilot_engine.get_assistance_state()
    lines = transcript_manager.get_display_lines(limit=40)

    root = Layout()
    if assistance.is_active:
        root.split_column(
            Layout(name="header", size=3),
            Layout(name="main"),
            Layout(name="assistance", size=15),
            Layout(name="footer", size=3),
        )
    else:
        root.split_column(
            Layout(name="header", size=3),
            Layout(name="main"),
            Layout(name="footer", size=3),
        )
    root["main"].split_row(
        Layout(name="transcript", ratio=2),
        Layout(name="copilot",    ratio=3),
    )
    root["copilot"].split_column(
        Layout(name="summary",         ratio=2),
        Layout(name="questions",       ratio=3),
        Layout(name="risks",           ratio=2),
        Layout(name="recommendations", ratio=2),
        Layout(name="actions",         ratio=2),
    )

    root["header"].update(_header_panel(duration, status, fetching))
    root["transcript"].update(_transcript_panel(lines))
    root["footer"].update(_footer_panel(status, state.last_updated))

    if assistance.is_active:
        root["assistance"].update(_assistance_panel(assistance))

    root["summary"].update(_section_panel(
        "📋", "MEETING SUMMARY",
        state.summary, "bright_blue"))
    root["questions"].update(_section_panel(
        "🔍", "DISCOVERY QUESTIONS",
        state.discovery_questions, "yellow"))
    root["risks"].update(_section_panel(
        "⚠", "TECHNICAL RISKS",
        state.technical_risks, _risk_color(state.technical_risks), "• None detected"))
    root["recommendations"].update(_section_panel(
        "💡", "RECOMMENDATIONS",
        state.recommendations, "green"))
    root["actions"].update(_section_panel(
        "✅", "ACTION ITEMS",
        state.action_items, "cyan"))

    return root


# ── Device listing / selection ────────────────────────────────────────────────

_ROLE_LABEL = {
    DeviceRole.AGGREGATE:    Text.from_markup("[green]✓ Recommended[/green]"),
    DeviceRole.BLACKHOLE:    Text.from_markup("[yellow]Virtual audio[/yellow]"),
    DeviceRole.MULTI_OUTPUT: Text.from_markup("[yellow]Virtual audio[/yellow]"),
    DeviceRole.DEFAULT:      Text(""),
}


def _list_devices(console: Console) -> None:
    aggregate_names = MicrophoneCapture.query_aggregate_device_names()
    table = Table(title="Audio Input Devices", box=box.SIMPLE_HEAVY, show_lines=False)
    table.add_column("Index", style="cyan", justify="center", no_wrap=True)
    table.add_column("Name")
    table.add_column("Ch",   justify="center", style="dim")
    table.add_column("Rate", justify="right",  style="dim")
    table.add_column("Role", no_wrap=True)
    for dev in MicrophoneCapture.list_devices():
        role = MicrophoneCapture.classify_device(dev.name, aggregate_names)
        table.add_row(
            str(dev.index), dev.name,
            str(dev.max_input_channels),
            f"{int(dev.default_samplerate)} Hz",
            _ROLE_LABEL[role],
        )
    console.print(table)


def _resolve_device(args: argparse.Namespace, console: Console):
    """Return (index, name, role, reason) for the chosen audio input device."""
    devices = MicrophoneCapture.list_devices()
    device_map = {dev.index: dev for dev in devices}
    aggregate_names = MicrophoneCapture.query_aggregate_device_names()

    if args.device is not None:
        dev = device_map.get(args.device)
        if dev is None:
            console.print(f"[red]Error:[/red] Device {args.device} not found.")
            sys.exit(1)
        return dev.index, dev.name, MicrophoneCapture.classify_device(dev.name, aggregate_names), ""

    prefer_name = getattr(args, "prefer_device", None)
    use_auto    = getattr(args, "auto_device", False)

    if use_auto or prefer_name:
        idx, reason = MicrophoneCapture.find_best_input_device(prefer_name=prefer_name)
    else:
        idx, reason = MicrophoneCapture.get_default_input_device_index(), ""

    if idx is None:
        console.print("[red]Error:[/red] No default input device. Use --device <index>.")
        sys.exit(1)

    dev = device_map.get(idx)
    name = dev.name if dev else "Unknown Device"
    role = MicrophoneCapture.classify_device(name, aggregate_names) if dev else DeviceRole.DEFAULT
    return idx, name, role, reason


def _print_capture_info(console: Console, index: int, name: str, role: DeviceRole, reason: str = "") -> None:
    if reason:
        console.print(f"Auto-selected: [green]{reason}[/green]")
    console.print(f"Listening on: [bold][{index}] {name}[/bold]\n")
    console.print(f"  [green]✓[/green]  Your microphone")
    # Treat explicit --prefer-device selections as full-capture: the user knows their device.
    full_capture = (
        role in (DeviceRole.AGGREGATE, DeviceRole.BLACKHOLE, DeviceRole.MULTI_OUTPUT)
        or reason.startswith("name match")
    )
    if full_capture:
        console.print(f"  [green]✓[/green]  Zoom / Teams / Meet participants (both sides captured)")
    else:
        console.print(f"  [red]✗[/red]  Remote participants — [bold]NOT captured[/bold]")
        console.print()
        console.print(f"  [yellow]⚠[/yellow]  Remote participants will NOT be transcribed.")
        console.print(f"     Use [bold]--auto-device[/bold] or [bold]--prefer-device <name>[/bold] to select an Aggregate Device.")
        console.print(f"     Setup guide: [dim]docs/macos_zoom_setup.md[/dim]")
    console.print()


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Enterprise AI Meeting Copilot")
    parser.add_argument("--device",            type=int,   default=None,  help="Audio input device index.")
    parser.add_argument("--auto-device",       action="store_true",       help="Auto-select best device (Aggregate > BlackHole > default mic).")
    parser.add_argument("--prefer-device",     type=str,   default=None,  metavar="NAME", help="Select device by name substring, e.g. --prefer-device 'meeting'.")
    parser.add_argument("--model-size",        type=str,   default="small")
    parser.add_argument("--device-type",       type=str,   default="cpu",  help="cpu or cuda")
    parser.add_argument("--initial-prompt",    type=str,   default="Kong AI Gateway enterprise meeting.")
    parser.add_argument("--silence-threshold", type=float, default=0.005)
    parser.add_argument("--silence-seconds",   type=float, default=1.2)
    parser.add_argument("--max-phrase-seconds",type=float, default=12.0)
    parser.add_argument("--copilot-interval",  type=float, default=20.0,  help="Minimum seconds between AI calls.")
    parser.add_argument("--cpu-threads",       type=int,   default=4)
    parser.add_argument("--meeting-name",      type=str,   default="",    help="Human-readable label for the session folder (default: random ID).")
    parser.add_argument("--meetings-dir",      type=str,   default="meetings", help="Root directory for meeting artifacts.")
    args = parser.parse_args()

    console = Console()
    _list_devices(console)
    device_index, device_name, device_role, selection_reason = _resolve_device(args, console)
    _print_capture_info(console, device_index, device_name, device_role, selection_reason)

    # Load Whisper before entering Live so its output isn't captured by the alternate screen.
    console.print(f"\nLoading Whisper [bold]'{args.model_size}'[/bold] on [bold]'{args.device_type}'[/bold]...")
    compute_type = "int8" if args.device_type == "cpu" else "float16"
    whisper = WhisperModel(
        args.model_size,
        device=args.device_type,
        compute_type=compute_type,
        cpu_threads=args.cpu_threads,
    )
    console.print("[green]✓[/green] Model ready — launching dashboard...\n")

    # ── Service graph ────────────────────────────────────────────────────────
    start_time = time.time()
    status_ref = ["Listening..."]
    stop_flag = threading.Event()

    transcript_manager = TranscriptManager(max_context_words=1200)
    llm_gateway = KongGatewayClient()
    copilot_engine = CopilotEngine(
        transcript_manager=transcript_manager,
        llm_gateway=llm_gateway,
        interval_seconds=args.copilot_interval,
    )

    # ── Persistence ──────────────────────────────────────────────────────────
    store = MeetingStore(base_dir=args.meetings_dir, meeting_name=args.meeting_name)
    store.open(
        model=f"gemini-3.1-flash-lite / whisper-{args.model_size}",
        persona="CSM/SE",
    )
    console.print(f"[dim]Recording to:[/dim] [bold]{store.session_dir}[/bold]\n")

    def make_layout() -> Layout:
        return _build_layout(transcript_manager, copilot_engine, start_time, status_ref[0])

    # ── Dashboard ────────────────────────────────────────────────────────────
    with Live(make_layout(), screen=True, refresh_per_second=4) as live:

        # Trigger immediate redraw and persist when AI state changes
        def _on_copilot_update() -> None:
            live.update(make_layout())
            store.update_copilot(copilot_engine.get_state())

        copilot_engine.set_on_update(_on_copilot_update)

        # Background thread keeps the duration counter and "last updated" age live
        def _timer_loop() -> None:
            while not stop_flag.is_set():
                live.update(make_layout())
                time.sleep(0.5)

        threading.Thread(target=_timer_loop, daemon=True).start()

        phrase_queue: queue.Queue = queue.Queue()
        vad = VadAccumulator(
            sample_rate=16000,
            on_phrase_ready=phrase_queue.put,
            silence_threshold=args.silence_threshold,
            silence_seconds=args.silence_seconds,
            max_phrase_seconds=args.max_phrase_seconds,
            chunk_samples=4000,
        )
        mic = MicrophoneCapture(device_index=device_index, sample_rate=16000, chunk_samples=4000)
        mic.start(on_chunk=vad.feed)
        copilot_engine.start()

        try:
            while True:
                try:
                    audio = phrase_queue.get(timeout=0.2)
                except queue.Empty:
                    continue

                status_ref[0] = "Transcribing..."
                live.update(make_layout())

                segs, _ = whisper.transcribe(
                    audio,
                    language="en",
                    beam_size=5,
                    vad_filter=True,
                    initial_prompt=args.initial_prompt,
                    vad_parameters=dict(min_speech_duration_ms=200, min_silence_duration_ms=500),
                )
                text = " ".join(s.text for s in segs).strip()
                if text:
                    transcript_manager.add_segment(speaker="Speaker", text=text)
                    store.append_transcript("Speaker", text)
                    copilot_engine.notify_new_speech()

                status_ref[0] = "Listening..."
                live.update(make_layout())

        except KeyboardInterrupt:
            pass
        finally:
            stop_flag.set()
            copilot_engine.stop()
            mic.stop()

    # Live context is now closed; terminal is restored.
    store.close(transcript_manager, copilot_engine.get_state())
    console.print(f"\n[green]✓[/green] Meeting saved: [bold]{store.session_dir}[/bold]")
    console.print(f"  [dim]final_report.md — {store.session_dir}/final_report.md[/dim]")


if __name__ == "__main__":
    main()
