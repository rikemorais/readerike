"""SubtitleTrack entity — describes one embedded subtitle stream in a video."""

from pydantic import BaseModel


class SubtitleTrack(BaseModel):
    """A single subtitle stream inside a video container (e.g. fansub tracks).

    Attributes:
        index: 0-based index among subtitle streams only (matches FFmpeg's
               `s:N` stream specifier — not the container's absolute
               stream index).
        codec_name: Subtitle codec (e.g. 'ass', 'subrip', 'mov_text').
                    Text-based codecs can be extracted; image-based ones
                    (e.g. 'hdmv_pgs_subtitle', 'dvd_subtitle') cannot.
        language: BCP-47 language tag from the container's metadata, when
                  the file declares one.
        title: Free-text stream title from the container's metadata, if any.
    """

    index: int
    codec_name: str = "unknown"
    language: str | None = None
    title: str | None = None

    model_config = {"frozen": True}
