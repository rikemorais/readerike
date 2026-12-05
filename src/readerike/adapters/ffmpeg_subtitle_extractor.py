"""FFmpegSubtitleExtractor — extracts and parses embedded subtitles from video.

Converts a text-based embedded subtitle stream (ASS/SSA/SubRip/MOV text) to
ASS via FFmpeg, then parses its [Events] section directly (rather than going
through SRT) so each cue's *Style* is preserved. This matters because
fansub ASS files routinely bundle several logically distinct tracks under
one subtitle stream — spoken dialogue, opening/ending song lyrics, karaoke
timing broken down syllable-by-syllable, on-screen sign translations — each
tagged with its own Style. Naively extracting every cue mixes romanized
Japanese lyrics and single-syllable karaoke fragments into what's supposed
to be a clean, single-language dialogue transcript. We keep only the style
that represents actual dialogue and drop the rest.

Image-based formats (PGS, VobSub) can't be converted this way — FFmpeg will
fail extraction, surfaced as AudioExtractionError.
"""

import logging
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import ffmpeg

from readerike.core.entities.transcription import Transcription, TranscriptionSegment
from readerike.core.exceptions import AudioExtractionError
from readerike.core.ports.subtitle_extractor import ISubtitleExtractor

logger = logging.getLogger(__name__)

# Text-based subtitle codecs FFmpeg can convert. Image-based ones
# (PGS/VobSub/DVB) render subtitles as bitmaps and have no extractable text.
TEXT_BASED_SUBTITLE_CODECS = frozenset(
    {"ass", "ssa", "subrip", "srt", "mov_text", "webvtt", "text"}
)

_ASS_OVERRIDE_RE = re.compile(r"\{[^}]*\}")  # {\an8\pos(...)} etc.
_ASS_DRAWING_RE = re.compile(r"\\p[1-9]")  # enters vector-drawing mode (not text)
_ASS_DEFAULT_STYLE = "default"


@dataclass
class _AssLine:
    style: str
    start: float
    end: float
    text: str


def _parse_ass_time(ts: str) -> float:
    """Parse an ASS timestamp ('H:MM:SS.cc', centiseconds) into seconds."""
    h, m, rest = ts.split(":")
    s, cs = rest.split(".")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(cs) / 100


def _clean_ass_text(raw: str) -> str:
    text = _ASS_OVERRIDE_RE.sub("", raw)
    text = text.replace("\\N", " ").replace("\\n", " ").replace("\\h", " ")
    return re.sub(r"\s+", " ", text).strip()


def _parse_ass_events(ass_text: str) -> list[_AssLine]:
    """Parse the [Events] section of an ASS/SSA file into dialogue lines."""
    lines: list[_AssLine] = []
    in_events = False
    field_order: list[str] = []

    for raw_line in ass_text.splitlines():
        line = raw_line.strip()
        if line.startswith("[") and line.endswith("]"):
            in_events = line.lower() == "[events]"
            continue
        if not in_events or not line:
            continue
        if line.lower().startswith("format:"):
            field_order = [f.strip().lower() for f in line.split(":", 1)[1].split(",")]
            continue
        if not line.lower().startswith("dialogue:") or not field_order:
            continue

        _, _, rest = line.partition(":")
        parts = rest.strip().split(",", len(field_order) - 1)
        if len(parts) != len(field_order):
            continue
        row = dict(zip(field_order, parts, strict=True))

        raw_text = row.get("text", "")
        if _ASS_DRAWING_RE.search(raw_text):
            continue  # vector-drawn karaoke effect, not real text
        text = _clean_ass_text(raw_text)
        if not text or not any(c.isalpha() for c in text):
            continue

        try:
            start = _parse_ass_time(row["start"])
            end = _parse_ass_time(row["end"])
        except (KeyError, ValueError):
            continue

        lines.append(
            _AssLine(
                style=row.get("style", "Default") or "Default",
                start=start,
                end=end,
                text=text,
            )
        )

    return lines


def _select_dialogue_style(lines: list[_AssLine]) -> str:
    """Pick the style that represents actual spoken dialogue.

    Fansub ASS files use separate styles for dialogue vs. songs, karaoke,
    and on-screen signs. 'Default' is the near-universal convention for
    the main dialogue track; when absent, fall back to whichever style
    carries the most total text — regular dialogue dominates an episode's
    text volume, whereas karaoke/song styles tend to be many short
    fragments (syllable-by-syllable timing).
    """
    text_volume_by_style: dict[str, int] = {}
    for line in lines:
        text_volume_by_style[line.style] = text_volume_by_style.get(line.style, 0) + len(line.text)

    for style in text_volume_by_style:
        if style.strip().lower() == _ASS_DEFAULT_STYLE:
            return style
    return max(text_volume_by_style, key=lambda s: text_volume_by_style[s])


class FFmpegSubtitleExtractor(ISubtitleExtractor):
    """Extract an embedded subtitle stream and parse it into a Transcription."""

    def extract(
        self, video_path: Path, subtitle_track: int, language: str | None = None
    ) -> Transcription:
        logger.debug(
            "Extracting subtitle track %d from %s (language=%s)",
            subtitle_track,
            video_path,
            language or "unknown",
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            ass_path = Path(tmp_dir) / f"{video_path.stem}.ass"
            try:
                (
                    ffmpeg.input(str(video_path))[f"s:{subtitle_track}"]
                    .output(str(ass_path), format="ass")
                    .overwrite_output()
                    .run(quiet=True)
                )
            except ffmpeg.Error as exc:
                stderr = exc.stderr.decode() if exc.stderr else "no stderr"
                raise AudioExtractionError(
                    f"FFmpeg failed to extract subtitle track {subtitle_track} "
                    f"from {video_path} (image-based subtitle formats like PGS/VobSub "
                    f"aren't supported): {stderr}"
                ) from exc

            ass_text = ass_path.read_text(encoding="utf-8", errors="replace")

        all_lines = _parse_ass_events(ass_text)
        if not all_lines:
            raise AudioExtractionError(
                f"No readable subtitle cues found in track {subtitle_track} of {video_path}"
            )

        dialogue_style = _select_dialogue_style(all_lines)
        dialogue_lines = [line for line in all_lines if line.style == dialogue_style]
        dropped = len(all_lines) - len(dialogue_lines)
        if dropped:
            logger.info(
                "Kept %d dialogue cues (style=%r), dropped %d cues from other styles "
                "(songs/karaoke/signs) in track %d",
                len(dialogue_lines),
                dialogue_style,
                dropped,
                subtitle_track,
            )

        dialogue_lines.sort(key=lambda line: line.start)
        segments = [
            TranscriptionSegment(start=line.start, end=line.end, text=line.text)
            for line in dialogue_lines
        ]

        return Transcription(
            video_path=video_path,
            text=" ".join(seg.text for seg in segments),
            segments=segments,
            language=language or "unknown",
            model_name="embedded-subtitle",
        )
