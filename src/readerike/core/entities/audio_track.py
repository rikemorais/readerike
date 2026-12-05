"""AudioTrack entity — describes one audio stream within a video container."""

from pydantic import BaseModel


class AudioTrack(BaseModel):
    """A single audio stream inside a video file (e.g. dub/original tracks).

    Attributes:
        index: 0-based index among audio streams only (matches FFmpeg's
               `a:N` stream specifier — not the container's absolute
               stream index).
        codec_name: Audio codec (e.g. 'aac', 'ac3', 'flac').
        language: BCP-47 language tag from the container's metadata, when
                  the file declares one (common in MKV dubs/multi-audio rips).
        title: Free-text stream title from the container's metadata, if any.
        channels: Number of audio channels.
    """

    index: int
    codec_name: str = "unknown"
    language: str | None = None
    title: str | None = None
    channels: int | None = None

    model_config = {"frozen": True}
