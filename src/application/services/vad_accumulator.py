from typing import Callable, List

import numpy as np


class VadAccumulator:
    def __init__(
        self,
        sample_rate: int,
        on_phrase_ready: Callable[[np.ndarray], None],
        silence_threshold: float = 0.005,
        silence_seconds: float = 1.2,
        max_phrase_seconds: float = 12.0,
        chunk_samples: int = 4000,
    ):
        self.sample_rate = sample_rate
        self.on_phrase_ready = on_phrase_ready
        self.silence_threshold = silence_threshold
        self.silence_seconds = silence_seconds
        self.max_phrase_seconds = max_phrase_seconds
        self.chunk_samples = chunk_samples

        self._buffer: List[np.ndarray] = []
        self._silence_counter: float = 0.0
        self._is_speaking: bool = False

    def feed(self, chunk: np.ndarray) -> None:
        rms = float(np.sqrt(np.mean(chunk ** 2)))
        chunk_duration = self.chunk_samples / self.sample_rate

        if rms < self.silence_threshold:
            self._silence_counter += chunk_duration
        else:
            self._silence_counter = 0.0
            self._is_speaking = True

        self._buffer.append(chunk)
        accumulated = len(self._buffer) * chunk_duration

        silence_end = self._silence_counter >= self.silence_seconds and self._is_speaking
        max_reached = accumulated >= self.max_phrase_seconds

        if (silence_end or max_reached) and self._buffer:
            audio = np.concatenate(self._buffer).flatten()
            self._buffer = []
            self._is_speaking = False
            self._silence_counter = 0.0
            if len(audio) >= int(self.sample_rate * 0.5):
                self.on_phrase_ready(audio)
