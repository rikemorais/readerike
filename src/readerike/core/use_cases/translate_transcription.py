"""TranslateTranscriptionUseCase — translates a finished transcription on demand."""

import logging
from collections.abc import Callable

from readerike.core.entities.transcription import Transcription, TranscriptionSegment
from readerike.core.ports.translator import ITranslator

logger = logging.getLogger(__name__)

# Called as on_progress(segments_done, segments_total) after each segment.
ProgressCallback = Callable[[int, int], None]


class TranslateTranscriptionUseCase:
    """Translate a Transcription's text and segments into another language.

    Stateless and read-only: the source Transcription (and the job it
    belongs to) is never mutated — callers decide whether to cache or
    persist the result.
    """

    def __init__(self, translator: ITranslator) -> None:
        self._translator = translator

    def execute(
        self,
        transcription: Transcription,
        target_lang: str,
        on_progress: ProgressCallback | None = None,
    ) -> Transcription:
        """Return a new Transcription translated into *target_lang*.

        Args:
            transcription: The source transcription to translate.
            target_lang: BCP-47 target language code (e.g. 'pt', 'en').
            on_progress: Optional callback invoked as `(done, total)` after
                         each segment is translated, for progress reporting.

        Returns:
            A new Transcription with translated text/segments and
            language set to *target_lang*. Returned unchanged (language
            included) when the source is already in the target language.
        """
        source_lang = transcription.language
        if source_lang == target_lang:
            return transcription

        logger.info("Translating transcription from '%s' to '%s'", source_lang, target_lang)

        total = len(transcription.segments)
        translated_segments: list[TranscriptionSegment] = []
        for i, seg in enumerate(transcription.segments, start=1):
            translated_segments.append(
                TranscriptionSegment(
                    start=seg.start,
                    end=seg.end,
                    text=self._translator.translate(seg.text, source_lang, target_lang),
                )
            )
            if on_progress:
                on_progress(i, total)

        translated_text = (
            " ".join(seg.text for seg in translated_segments)
            if translated_segments
            else self._translator.translate(transcription.text, source_lang, target_lang)
        )

        return Transcription(
            video_path=transcription.video_path,
            text=translated_text,
            segments=translated_segments,
            language=target_lang,
            model_name=transcription.model_name,
        )
