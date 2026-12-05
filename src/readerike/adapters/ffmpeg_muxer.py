"""FFmpegSubtitleMuxer — embeds a subtitle track into a copy of the source video.

Remuxes (no re-encoding of video/audio — fast, seconds even for large
files): the original streams are stream-copied as-is, and the given
segments are added as one additional soft subtitle track. The result is a
new video file the user can download and play with the subtitle available
as a selectable track, alongside whatever tracks the source already had.
"""

import logging
import subprocess  # nosec B404 - lista fixa de argumentos, sem shell
from pathlib import Path

from readerike.adapters.ffmpeg_extractor import probe_subtitle_tracks
from readerike.core.entities.transcription import TranscriptionSegment
from readerike.core.exceptions import AudioExtractionError
from readerike.infrastructure.srt_format import segments_to_srt

logger = logging.getLogger(__name__)

# Matroska/WebM/AVI accept SRT natively; MP4/MOV need the mov_text codec.
_MOV_TEXT_CONTAINERS = frozenset({".mp4", ".mov"})


def mux_subtitle(
    video_path: Path,
    segments: list[TranscriptionSegment],
    language: str,
    output_dir: Path,
) -> Path:
    """Add *segments* as a new subtitle track to a copy of *video_path*.

    Args:
        video_path: Path to the source video.
        segments: Time-aligned cues to embed (e.g. a job's transcription or
                  translation — whatever the caller wants burned in as a
                  soft subtitle).
        language: BCP-47 tag to label the new subtitle track with.
        output_dir: Directory to write the muxed video and the
                    intermediate .srt file to.

    Returns:
        Path to the newly created video file (same container/extension as
        the source).

    Raises:
        AudioExtractionError: If FFmpeg fails to remux, or the container
                               doesn't support adding a subtitle track.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    srt_path = output_dir / "subtitle.srt"
    srt_path.write_text(segments_to_srt(segments), encoding="utf-8")

    suffix = video_path.suffix.lower()
    subtitle_codec = "mov_text" if suffix in _MOV_TEXT_CONTAINERS else "srt"
    output_path = output_dir / f"muxed{suffix}"

    # Index the new track will land at in the output, so the language tag
    # is attached to the right stream (the source may already have subs).
    existing_subtitle_count = len(probe_subtitle_tracks(video_path))

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-i",
        str(srt_path),
        "-map",
        "0",
        "-map",
        "1",
        "-c",
        "copy",
        # Scoped to the new subtitle stream's exact output index — a blanket
        # "-c:s" would re-encode the source's *existing* subtitle streams
        # too (e.g. downgrading a styled ASS track to plain SubRip).
        f"-c:s:{existing_subtitle_count}",
        subtitle_codec,
        f"-metadata:s:s:{existing_subtitle_count}",
        f"language={language}",
        f"-metadata:s:s:{existing_subtitle_count}",
        "title=readerike translation",
        str(output_path),
    ]

    logger.debug("Muxing subtitle into %s: %s", video_path, " ".join(cmd))
    # Argument list is built here from Paths and fixed flags; no shell, no
    # user-controlled string interpolation.
    result = subprocess.run(cmd, capture_output=True, check=False)  # noqa: S603  # nosec B603
    if result.returncode != 0:
        raise AudioExtractionError(
            f"FFmpeg failed to mux subtitle into {video_path}: "
            f"{result.stderr.decode(errors='replace')}"
        )

    return output_path
