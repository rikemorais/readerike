"""ITranslator port — defines the contract for text translation engines."""

from abc import ABC, abstractmethod


class ITranslator(ABC):
    """Translate plain text between languages.

    Extension point: swap the local Argos Translate engine for a cloud
    provider by supplying a new ITranslator adapter.
    """

    @abstractmethod
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate *text* from *source_lang* to *target_lang*.

        Args:
            text: The source text.
            source_lang: BCP-47 source language code (e.g. 'en').
            target_lang: BCP-47 target language code (e.g. 'pt').

        Returns:
            The translated text. Returns *text* unchanged when
            source_lang == target_lang.

        Raises:
            TranslationError: If the translation engine fails or the
                               language pair is unsupported.
        """
