"""FFmpegAudioExtractor — extracts audio from video using FFmpeg."""

import logging
from pathlib import Path
from typing import Any

import ffmpeg

from readerike.core.entities.audio_track import AudioTrack
from readerike.core.entities.subtitle_track import SubtitleTrack
from readerike.core.entities.video import Video
from readerike.core.exceptions import AudioExtractionError
from readerike.core.ports.audio_extractor import IAudioExtractor

logger = logging.getLogger(__name__)

# Audio settings optimised for Whisper: 16kHz mono WAV
_SAMPLE_RATE = 16_000
_CHANNELS = 1
_CODEC = "pcm_s16le"


def _ffprobe_streams(video_path: Path) -> list[dict[str, Any]]:
    try:
        info = ffmpeg.probe(str(video_path))
    except ffmpeg.Error as exc:
        stderr = exc.stderr.decode() if exc.stderr else "no stderr"
        raise AudioExtractionError(f"FFprobe failed for {video_path}: {stderr}") from exc
    streams: list[dict[str, Any]] = info.get("streams", [])
    return streams


def probe_audio_tracks(video_path: Path) -> list[AudioTrack]:
    """List the audio streams in *video_path* (e.g. original + dub tracks).

    Args:
        video_path: Path to the video file.

    Returns:
        One AudioTrack per audio stream, in FFmpeg's `a:N` stream order.

    Raises:
        AudioExtractionError: If FFprobe fails to read the file.
    """
    tracks: list[AudioTrack] = []
    for stream in _ffprobe_streams(video_path):
        if stream.get("codec_type") != "audio":
            continue
        tags = stream.get("tags", {}) or {}
        tracks.append(
            AudioTrack(
                index=len(tracks),
                codec_name=stream.get("codec_name", "unknown"),
                language=tags.get("language"),
                title=tags.get("title"),
                channels=stream.get("channels"),
            )
        )
    return tracks


def probe_subtitle_tracks(video_path: Path) -> list[SubtitleTrack]:
    """List the embedded subtitle streams in *video_path* (e.g. fansub tracks).

    Args:
        video_path: Path to the video file.

    Returns:
        One SubtitleTrack per subtitle stream, in FFmpeg's `s:N` stream order.
        Includes image-based codecs (PGS/VobSub) too — callers should check
        codec_name before attempting extraction, since only text-based
        formats can be converted.

    Raises:
        AudioExtractionError: If FFprobe fails to read the file.
    """
    tracks: list[SubtitleTrack] = []
    for stream in _ffprobe_streams(video_path):
        if stream.get("codec_type") != "subtitle":
            continue
        tags = stream.get("tags", {}) or {}
        tracks.append(
            SubtitleTrack(
                index=len(tracks),
                codec_name=stream.get("codec_name", "unknown"),
                language=tags.get("language"),
                title=tags.get("title"),
            )
        )
    return tracks


class FFmpegAudioExtractor(IAudioExtractor):
    """Implements IAudioExtractor using the ffmpeg-python library.

    Produces a 16 kHz mono WAV file, which is the format recommended by
    OpenAI Whisper for best accuracy and lowest memory usage.
    """

    def extract(self, video: Video, output_path: Path, audio_track: int | None = None) -> Path:
        """Extract audio from *video* and write a 16 kHz mono WAV to *output_path*.

        Args:
            video: Source video entity (path must exist).
            output_path: Target path for the extracted audio.
            audio_track: 0-based index among the video's audio streams to
                         extract (e.g. an English dub instead of the
                         original track). None uses FFmpeg's default
                         (first) audio stream.

        Returns:
            The resolved path of the written audio file.

        Raises:
            AudioExtractionError: On any FFmpeg failure.
        """
        # Force .wav extension so downstream tools receive a valid format
        output_path = output_path.with_suffix(".wav")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        logger.debug(
            "FFmpeg extracting audio: %s → %s (sr=%d, ch=%d, track=%s)",
            video.path,
            output_path,
            _SAMPLE_RATE,
            _CHANNELS,
            audio_track if audio_track is not None else "default",
        )

        input_node = ffmpeg.input(str(video.path))
        audio_stream = (
            input_node[f"a:{audio_track}"] if audio_track is not None else input_node.audio
        )

        try:
            (
                audio_stream.output(
                    str(output_path),
                    ar=_SAMPLE_RATE,
                    ac=_CHANNELS,
                    acodec=_CODEC,
                )
                .overwrite_output()
                .run(quiet=True)
            )
        except ffmpeg.Error as exc:
            stderr = exc.stderr.decode() if exc.stderr else "no stderr"
            raise AudioExtractionError(
                f"FFmpeg failed to extract audio from {video.path}: {stderr}"
            ) from exc

        return output_path
