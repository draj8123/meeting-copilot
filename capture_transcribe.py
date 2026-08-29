import os
import sys
import time
import queue
import argparse
import threading
import asyncio
import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from conversation_manager import ConversationManager
from copilot_client import GeminiCopilotClient

# Thread-safe queue to store audio chunks from the sounddevice stream callback
audio_queue = queue.Queue()

# Global state variables for background thread rendering
copilot_output = "AI Copilot is listening... Suggestions will appear here shortly."
is_fetching_copilot = False
last_copilot_update_time = 0.0
has_new_speech = False
lock = threading.Lock()

def audio_callback(indata, frames, time_info, status):
    """This is called for each audio block by sounddevice."""
    if status:
        print(f"Status alert: {status}", file=sys.stderr)
    # Put a copy of the input data in the queue
    audio_queue.put(indata.copy())

def list_devices():
    """Prints all available audio input and output devices."""
    print("\n=== Available Audio Devices ===")
    devices = sd.query_devices()
    for idx, dev in enumerate(devices):
        max_in = dev.get('max_input_channels', 0)
        max_out = dev.get('max_output_channels', 0)
        direction = ""
        if max_in > 0 and max_out > 0:
            direction = "Input/Output"
        elif max_in > 0:
            direction = "Input"
        elif max_out > 0:
            direction = "Output"
            
        print(f"[{idx}]: {dev['name']} ({direction}, sample rate: {dev['default_samplerate']})")
    print("===============================\n")

def format_timestamp(seconds: float) -> str:
    """Formats float seconds into a human-readable HH:MM:SS string."""
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"

def redraw_screen(conv_mgr: ConversationManager, status_msg: str = "[Listening...]"):
    """
    Clears the screen and redraws the split terminal layout containing:
    1. The last 12 transcript segments.
    2. The latest AI Copilot output.
    """
    with lock:
        current_copilot = copilot_output
        current_fetching = is_fetching_copilot

    # ANSI escape to clear terminal and move cursor to top-left (flicker-free)
    print("\033[H\033[J", end="")
    
    # Header
    print("=" * 80)
    print(f"🎙️ LIVE MEETING TRANSCRIPT (Scrolling)")
    print("=" * 80)
    
    # 1. Transcript list
    lines = conv_mgr.get_display_lines(limit=12)
    if not lines:
        print("\n   (No speech captured yet. Speak into your microphone...)\n")
    else:
        for line in lines:
            print(line)
            
    # 2. AI Copilot Separator
    print("\n" + "=" * 80)
    status_suffix = " (Refreshing...)" if current_fetching else ""
    print(f"🤖 AI COPILOT UPDATES{status_suffix}")
    print("=" * 80)
    print(current_copilot)
    print("=" * 80)
    print(f"Status: {status_msg} | Press Ctrl+C to Stop.")
    print("=" * 80)
    sys.stdout.flush()

def run_gemini_update(client, context, conv_mgr, callback_redraw):
    """
    Executes the direct Gemini API call in a background thread to prevent
    blocking the audio queue and transcribing loops.
    """
    global copilot_output, is_fetching_copilot
    
    try:
        # Run async function under a new event loop inside this background thread
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(client.generate_suggestions(context))
        loop.close()
    except Exception as e:
        result = f"[Background Error generating suggestions: {str(e)}]"

    with lock:
        copilot_output = result
        is_fetching_copilot = False

    # Trigger screen refresh
    callback_redraw(conv_mgr)

def main():
    global is_fetching_copilot, last_copilot_update_time, has_new_speech

    parser = argparse.ArgumentParser(description="Live Audio Capturing and Real-Time AI Copilot Dashboard")
    parser.add_argument("--device", type=int, default=None, help="Audio input device index.")
    parser.add_argument("--model-size", type=str, default="small", help="Whisper model size.")
    parser.add_argument("--device-type", type=str, default="cpu", help="Device to run Whisper on (cpu, cuda).")
    parser.add_argument("--initial-prompt", type=str, default="Dhanush Kong AI Gateway professional meeting speech transcription.", help="Initial prompt to bias vocabulary spelling.")
    parser.add_argument("--silence-threshold", type=float, default=0.005, help="RMS energy threshold for VAD.")
    parser.add_argument("--silence-seconds", type=float, default=1.2, help="Seconds of silence to trigger phrase end.")
    parser.add_argument("--max-phrase-seconds", type=float, default=12.0, help="Maximum seconds before forcing transcription.")
    parser.add_argument("--copilot-interval", type=float, default=20.0, help="Seconds to wait between AI Copilot requests.")
    parser.add_argument("--cpu-threads", type=int, default=4, help="Number of CPU threads for Faster-Whisper.")
    args = parser.parse_args()

    # List audio devices first in case user needs to select index
    list_devices()

    # Select device index
    if args.device is None:
        try:
            default_device = sd.query_devices(kind='input')
            device_index = default_device['index']
        except sd.PortAudioError:
            print("Error: No default input device found. Please specify device index using --device.")
            sys.exit(1)
    else:
        device_index = args.device

    # Initialize modular components
    conv_mgr = ConversationManager(max_context_minutes=10.0)
    
    # Initialize the Direct Gemini Client (Decoupled & Swappable)
    copilot_client = GeminiCopilotClient(model="gemini-1.5-flash")

    # Load Faster-Whisper model
    print(f"\nLoading Faster-Whisper model '{args.model_size}' on '{args.device_type}'...")
    compute_type = "int8" if args.device_type == "cpu" else "float16"
    model = WhisperModel(
        args.model_size,
        device=args.device_type,
        compute_type=compute_type,
        cpu_threads=args.cpu_threads
    )
    print("Model loaded. Initializing stream...")

    # Audio configurations
    sample_rate = 16000 # Whisper operates on 16kHz
    channels = 1        # Mono
    chunk_samples = 4000 # 0.25 seconds chunk size

    # Recording state variables
    audio_buffer = []
    start_time = time.time()
    phrase_start_offset = 0.0
    silence_counter = 0.0
    is_speaking = False

    # Open the recording stream
    stream = sd.InputStream(
        samplerate=sample_rate,
        channels=channels,
        device=device_index,
        callback=audio_callback,
        blocksize=chunk_samples,
        dtype=np.float32
    )

    # Initial dashboard rendering
    redraw_screen(conv_mgr, status_msg="[Ready] Speak or start audio.")

    with stream:
        try:
            while True:
                # Retrieve audio from callback queue
                try:
                    chunk = audio_queue.get(timeout=0.1)
                except queue.Empty:
                    # Idle check: trigger copilot update if we have new speech and the interval elapsed
                    time_now = time.time()
                    if has_new_speech and not is_fetching_copilot and (time_now - last_copilot_update_time >= args.copilot_interval):
                        is_fetching_copilot = True
                        last_copilot_update_time = time_now
                        has_new_speech = False
                        
                        # Dispatch background thread for Gemini
                        t = threading.Thread(
                            target=run_gemini_update,
                            args=(copilot_client, conv_mgr.get_recent_context(), conv_mgr, redraw_screen)
                        )
                        t.daemon = True
                        t.start()
                        redraw_screen(conv_mgr, status_msg="[Triggering AI Copilot Update...]")
                    continue

                # Calculate RMS energy of the chunk
                rms = np.sqrt(np.mean(chunk**2))
                
                # Check for silence or active speech
                if rms < args.silence_threshold:
                    silence_counter += (chunk_samples / sample_rate)
                else:
                    silence_counter = 0.0
                    if not is_speaking:
                        is_speaking = True
                        phrase_start_offset = time.time() - start_time
                
                # Append audio to the buffer
                audio_buffer.append(chunk)

                # Time duration currently accumulated in buffer
                accumulated_seconds = (len(audio_buffer) * chunk_samples) / sample_rate

                should_finalize = False
                if accumulated_seconds > 0:
                    if silence_counter >= args.silence_seconds and is_speaking:
                        should_finalize = True
                    elif accumulated_seconds >= args.max_phrase_seconds:
                        should_finalize = True

                if should_finalize:
                    audio_data = np.concatenate(audio_buffer).flatten()
                    
                    # Reset buffers and states
                    audio_buffer = []
                    is_speaking = False
                    silence_counter = 0.0
                    
                    # Calculate timestamps
                    phrase_end_offset = time.time() - start_time
                    timestamp_str = f"[{format_timestamp(phrase_start_offset)} --> {format_timestamp(phrase_end_offset)}]"

                    # Skip empty/extremely short noise
                    if len(audio_data) < int(sample_rate * 0.5):
                        continue

                    # Transcribe segment
                    segments, info = model.transcribe(
                        audio_data,
                        language="en",
                        beam_size=5,
                        vad_filter=True,
                        initial_prompt=args.initial_prompt,
                        vad_parameters=dict(min_speech_duration_ms=200, min_silence_duration_ms=500)
                    )

                    text_segments = [seg.text for seg in segments]
                    text = " ".join(text_segments).strip()

                    if text:
                        # Append to rolling context manager
                        conv_mgr.add_segment(timestamp_str, "Speaker", text)
                        has_new_speech = True
                        
                        # Instantly redraw screen showing new transcript line
                        redraw_screen(conv_mgr, status_msg="[New speech added]")

        except KeyboardInterrupt:
            print("\nTranscription stopped by user.")
        except Exception as e:
            print(f"\nAn error occurred: {e}", file=sys.stderr)

if __name__ == "__main__":
    main()
