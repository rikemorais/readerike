"""SRT formatting — shared by the /download endpoint and subtitle muxing."""

from readerike.core.entities.transcription import TranscriptionSegment


def seconds_to_srt_timestamp(seconds: float) -> str:
    """Convert float seconds to an SRT timestamp: HH:MM:SS,mmm."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def segments_to_srt(segments: list[TranscriptionSegment]) -> str:
    """Render time-aligned segments as SRT-formatted text."""
    blocks = [
        f"{i}\n{seconds_to_srt_timestamp(seg.start)} --> "
        f"{seconds_to_srt_timestamp(seg.end)}\n{seg.text.strip()}\n"
        for i, seg in enumerate(segments, start=1)
    ]
    return "\n".join(blocks)
