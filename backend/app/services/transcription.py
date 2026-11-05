"""Speech to text with faster-whisper, cached per audio file.

Transcribing is by far the slowest step (minutes per hour of audio), so each file's words
are saved next to it as transcript_001.json and never transcribed twice.
"""
import json
import logging
import os
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")  # harmless Windows-only warning

import ctranslate2  # noqa: E402 - the line above must run first
from faster_whisper import WhisperModel  # noqa: E402

from app.config import MODELS_DIR  # noqa: E402

logger = logging.getLogger(__name__)

MODEL_SIZE = "base"  # measured on this laptop: ~26x real time on the GPU, ~15x on the CPU
LANGUAGE = "en"  # README: primary language English (also skips language detection)

# (word, seconds from the start of this audio file)
TrackWords = list[tuple[str, float]]


class Cancelled(Exception):
    """Raised when the user cancels a transcription halfway."""


def load_model(prefer_gpu: bool = True) -> tuple[WhisperModel, str]:
    """The NVIDIA GPU if there is one, otherwise the CPU. Returns the model and "GPU"/"CPU"."""
    if prefer_gpu and ctranslate2.get_cuda_device_count() > 0:
        try:
            return _load("cuda", "float16"), "GPU"
        except Exception:
            logger.warning("Couldn't use the GPU, falling back to the CPU", exc_info=True)
    return _load("cpu", "int8"), "CPU"


def _load(device: str, compute_type: str) -> WhisperModel:
    # Half the cores: the app and audio playback stay smooth while Whisper works
    threads = max(1, (os.cpu_count() or 2) // 2)
    options = dict(device=device, compute_type=compute_type, download_root=str(MODELS_DIR), cpu_threads=threads)
    try:
        # Offline first: after the one-time download, no internet is ever needed
        return WhisperModel(MODEL_SIZE, local_files_only=True, **options)
    except Exception:
        logger.info("Whisper model not downloaded yet - downloading it once")
        return WhisperModel(MODEL_SIZE, **options)


def transcribe_track(
    model: WhisperModel,
    audio_path: Path,
    cache_path: Path,
    on_progress: Callable[[float], None],
    should_stop: Callable[[], bool],
) -> TrackWords:
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if cached.get("model") == MODEL_SIZE:
            on_progress(1.0)
            return [(word, start) for word, start in cached["words"]]

    # Before returning, transcribe() decodes the whole file and finds the speech in it (VAD skips
    # silence) - about 40 s for an hour of audio, which can't be cancelled. After that it returns
    # a generator: the transcribing itself happens while we loop over the segments.
    segments, info = model.transcribe(str(audio_path), language=LANGUAGE, word_timestamps=True, vad_filter=True)
    if should_stop():
        raise Cancelled()
    words: TrackWords = []
    for segment in segments:
        if should_stop():
            raise Cancelled()
        words.extend((word.word.strip(), round(word.start, 2)) for word in segment.words or [])
        on_progress(min(1.0, segment.end / info.duration) if info.duration else 0.0)

    # Write to a temporary file, then swap it in: a crash can't leave a half-written cache
    temp_path = cache_path.with_suffix(".tmp")
    temp_path.write_text(json.dumps({"model": MODEL_SIZE, "words": words}), encoding="utf-8")
    temp_path.replace(cache_path)
    on_progress(1.0)
    return words
