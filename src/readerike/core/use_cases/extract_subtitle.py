"""ExtractSubtitleUseCase — extracts an embedded subtitle track instead of running ASR."""

import logging
from pathlib import Path

from readerike.core.entities.transcription import Transcription
from readerike.core.ports.repository import ITranscriptionRepository
from readerike.core.ports.subtitle_extractor import ISubtitleExtractor

logger = logging.getLogger(__name__)


class ExtractSubtitleUseCase:
    """Extract a video's embedded subtitle track and persist it.

    Mirrors TranscribeVideoUseCase's pipeline (extract → persist) but skips
    speech recognition entirely — for videos that already ship a text-based
    subtitle track (common in fansubs), this is faster and more accurate.
    """

    def __init__(
        self,
        subtitle_extractor: ISubtitleExtractor,
        repository: ITranscriptionRepository,
    ) -> None:
        self._subtitle_extractor = subtitle_extractor
        self._repository = repository

    def execute(
        self,
        video_path: Path,
        subtitle_track: int,
        output_dir: Path,
        language: str | None = None,
    ) -> Transcription:
        """Extract subtitle track *subtitle_track* from *video_path* and persist it.

        Args:
            video_path: Path to the source video.
            subtitle_track: 0-based index among the video's subtitle streams.
            output_dir: Directory where the transcription file will be saved.
            language: BCP-47 language tag from the track's metadata, if known.

        Returns:
            A fully populated Transcription entity.
        """
        logger.info("Extracting embedded subtitle track %d from: %s", subtitle_track, video_path)

        transcription = self._subtitle_extractor.extract(video_path, subtitle_track, language)

        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{video_path.stem}.json"
        saved_path = self._repository.save(transcription, output_path)
        logger.info("Subtitle transcription saved to: %s", saved_path)

        return transcription
