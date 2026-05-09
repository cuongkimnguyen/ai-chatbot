from __future__ import annotations

from pathlib import Path


class HuggingFaceSpeechGenerator:
    """Text-to-speech adapter using HuggingFace Transformers (MMS-TTS).

    Uses ``facebook/mms-tts-eng`` by default — a small, CPU-safe VITS model.
    The pipeline is loaded lazily on first call to avoid startup cost.

    If TTS generation fails for any reason the adapter writes a ``.txt``
    fallback file and returns its path so the rest of the workflow can
    continue without interruption.
    """

    DEFAULT_MODEL = "facebook/mms-tts-eng"

    def __init__(
        self,
        output_dir: str = "./outputs/audio",
        model: str = DEFAULT_MODEL,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._model_name = model
        self._pipe = None

    # ------------------------------------------------------------------
    # Public interface (matches tools.speech.SpeechGenerator protocol)
    # ------------------------------------------------------------------

    def generate(self, text: str, session_id: str, turn_id: int) -> str:
        """Generate speech for *text* and return the saved file path."""
        wav_path = self.output_dir / f"{session_id}_turn_{turn_id}.wav"
        try:
            import soundfile as sf  # lazy – avoids import cost when unused

            pipe = self._get_pipe()
            output = pipe(text)
            sf.write(str(wav_path), output["audio"], output["sampling_rate"])
            return str(wav_path)
        except Exception as exc:  # noqa: BLE001
            fallback = wav_path.with_suffix(".txt")
            fallback.write_text(f"[TTS unavailable: {exc}]\n{text}", encoding="utf-8")
            return str(fallback)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _get_pipe(self):
        if self._pipe is None:
            from transformers import pipeline  # lazy – avoids import on startup

            self._pipe = pipeline("text-to-speech", model=self._model_name)
        return self._pipe
