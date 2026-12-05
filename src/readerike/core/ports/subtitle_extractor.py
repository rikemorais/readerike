"""ISubtitleExtractor port — defines the contract for embedded-subtitle extraction."""

from abc import ABC, abstractmethod
from pathlib import Path

from readerike.core.entities.transcription import Transcription


class ISubtitleExtractor(ABC):
    """Extract an embedded subtitle track from a video as a Transcription.

    Alternative to ITranscriber for videos that already ship a text-based
    subtitle track (ASS/SSA/SubRip/MOV text) — faster and more accurate
    than running speech recognition, when available.
    """

    @abstractmethod
    def extract(
        self, video_path: Path, subtitle_track: int, language: str | None = None
    ) -> Transcription:
        """Extract and parse subtitle stream *subtitle_track* from *video_path*.

        Args:
            video_path: Path to the source video.
            subtitle_track: 0-based index among the video's subtitle streams.
            language: BCP-47 language tag from the track's metadata, if known.
                      Stored on the resulting Transcription as-is (defaults
                      to 'unknown' when not provided).

        Returns:
            A Transcription built from the subtitle's cues.

        Raises:
            AudioExtractionError: If extraction or parsing fails (e.g. an
                                   image-based subtitle format that can't be
                                   converted to text, or an empty track).
        """
