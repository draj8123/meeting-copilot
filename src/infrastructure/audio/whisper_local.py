import io
import numpy as np
from typing import Optional
from faster_whisper import WhisperModel
from src.application.interfaces.transcriber import ITranscriber
from src.infrastructure.logger import get_logger

logger = get_logger("WhisperTranscriber")

class WhisperTranscriber(ITranscriber):
    def __init__(self, model_size: str = "base", device: str = "cpu"):
        logger.info(f"Initializing Faster-Whisper model: size={model_size}, device={device}...")
        try:
            # compute_type="int8" is faster and lighter on CPU, "float16" on GPU
            compute_type = "int8" if device == "cpu" else "float16"
            self.model = WhisperModel(model_size, device=device, compute_type=compute_type)
            logger.info("Faster-Whisper model successfully loaded.")
        except Exception as e:
            logger.error(f"Failed to load Faster-Whisper model: {e}. Falling back to lazy initialization or mock.")
            self.model = None
            self.model_size = model_size
            self.device = device

    def _ensure_model(self):
        if self.model is None:
            compute_type = "int8" if self.device == "cpu" else "float16"
            self.model = WhisperModel(self.model_size, device=self.device, compute_type=compute_type)

    def transcribe(self, audio_data: bytes) -> str:
        """
        Expects raw 16-bit Mono PCM audio data at 16000Hz sample rate.
        """
        try:
            self._ensure_model()
            # Convert bytes buffer to np array float32
            audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            
            segments, info = self.model.transcribe(audio_np, beam_size=5)
            transcriptions = []
            for segment in segments:
                transcriptions.append(segment.text)
            
            return " ".join(transcriptions)
        except Exception as e:
            logger.error(f"Error during audio transcription: {e}")
            return ""

    def transcribe_file(self, file_path: str) -> str:
        try:
            self._ensure_model()
            segments, info = self.model.transcribe(file_path, beam_size=5)
            transcriptions = []
            for segment in segments:
                transcriptions.append(segment.text)
            return " ".join(transcriptions)
        except Exception as e:
            logger.error(f"Error transcribing audio file: {e}")
            return ""
