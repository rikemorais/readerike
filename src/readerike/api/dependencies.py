"""FastAPI dependency providers."""

from collections.abc import Callable
from functools import lru_cache

from readerike.adapters.argos_translator import ArgosTranslator
from readerike.adapters.ffmpeg_extractor import FFmpegAudioExtractor
from readerike.adapters.ffmpeg_subtitle_extractor import FFmpegSubtitleExtractor
from readerike.adapters.file_repository import FileTranscriptionRepository
from readerike.adapters.sqlite_job_repository import SQLiteJobRepository
from readerike.adapters.whisper_transcriber import WhisperTranscriber
from readerike.core.use_cases.extract_subtitle import ExtractSubtitleUseCase
from readerike.core.use_cases.transcribe_video import TranscribeVideoUseCase
from readerike.core.use_cases.translate_transcription import TranslateTranscriptionUseCase
from readerike.infrastructure.config import Settings


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_job_repository() -> SQLiteJobRepository:
    """Return the singleton SQLiteJobRepository.

    The repository is initialised during the app lifespan, so by the time
    a request arrives the database table already exists.
    """
    settings = get_settings()
    return SQLiteJobRepository(db_path=settings.db_path)


@lru_cache
def _get_transcriber(model_name: str) -> WhisperTranscriber:
    """Load (and cache) a WhisperTranscriber for *model_name*.

    Cached per model size so picking "large" then later "small" doesn't
    reload either from scratch — each size is loaded once and kept in
    memory for the lifetime of the process. Blocking (loads model weights
    into memory); call via asyncio.to_thread from async code.
    """
    settings = get_settings()
    return WhisperTranscriber(
        model_name=model_name,
        device=settings.whisper_device,
        download_root=str(settings.whisper_model_dir) if settings.whisper_model_dir else None,
    )


def get_use_case_for_model(model_name: str) -> TranscribeVideoUseCase:
    """Build a TranscribeVideoUseCase using the Whisper model *model_name*.

    This is what makes the per-job "model" selection (tiny/base/.../large)
    actually take effect, instead of always using the server-wide
    WHISPER_MODEL default.
    """
    return TranscribeVideoUseCase(
        audio_extractor=FFmpegAudioExtractor(),
        transcriber=_get_transcriber(model_name),
        repository=FileTranscriptionRepository(),
    )


def get_use_case_factory() -> Callable[[str], TranscribeVideoUseCase]:
    """FastAPI dependency wrapping get_use_case_for_model for testability."""
    return get_use_case_for_model


@lru_cache
def get_translate_use_case() -> TranslateTranscriptionUseCase:
    return TranslateTranscriptionUseCase(translator=ArgosTranslator())


@lru_cache
def get_subtitle_use_case() -> ExtractSubtitleUseCase:
    return ExtractSubtitleUseCase(
        subtitle_extractor=FFmpegSubtitleExtractor(),
        repository=FileTranscriptionRepository(),
    )
