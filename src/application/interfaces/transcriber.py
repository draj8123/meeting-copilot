from abc import ABC, abstractmethod

class ITranscriber(ABC):
    @abstractmethod
    def transcribe(self, audio_data: bytes) -> str:
        """
        Transcribe raw binary audio data chunk and return string text.
        """
        pass

    @abstractmethod
    def transcribe_file(self, file_path: str) -> str:
        """
        Transcribe a complete audio file and return the text.
        """
        pass
