"""ArgosTranslator — local, offline text translation using Argos Translate.

Keeps readerike's "nothing leaves your machine" guarantee: language packages
are downloaded once (like Whisper models) and cached on disk, translation
itself runs fully offline afterwards.
"""

import logging
import threading

from readerike.adapters.pt_br_normalizer import to_pt_br
from readerike.core.exceptions import TranslationError
from readerike.core.ports.translator import ITranslator

logger = logging.getLogger(__name__)

# Argos Translate's catalog is hub-and-spoke around English: most language
# pairs only exist as "xx -> en" and "en -> xx" packages. Pivoting through
# English lets us reach any installed language from any other.
_PIVOT = "en"

_install_lock = threading.Lock()


class ArgosTranslator(ITranslator):
    """Translate text offline using Argos Translate (CTranslate2 models)."""

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        if not text.strip() or source_lang == target_lang:
            return text

        try:
            import argostranslate.package
            import argostranslate.translate
        except ImportError as exc:
            raise TranslationError(
                "argostranslate is not installed. Run: pip install argostranslate"
            ) from exc

        try:
            self._ensure_installed(source_lang, target_lang)

            installed = argostranslate.translate.get_installed_languages()
            from_lang = next((lang for lang in installed if lang.code == source_lang), None)
            to_lang = next((lang for lang in installed if lang.code == target_lang), None)
            if from_lang is None or to_lang is None:
                raise TranslationError(
                    f"No translation path from '{source_lang}' to '{target_lang}'"
                )

            translation = from_lang.get_translation(to_lang)
            if translation is None:
                raise TranslationError(
                    f"No translation path from '{source_lang}' to '{target_lang}'"
                )
            result: str = translation.translate(text)

            # Argos only ships generic European-Portuguese "pt" — normalize
            # to Brazilian Portuguese since that's the only "pt" this app offers.
            if target_lang == "pt":
                result = to_pt_br(result)

            return result
        except TranslationError:
            raise
        except Exception as exc:
            raise TranslationError(
                f"Translation from '{source_lang}' to '{target_lang}' failed: {exc}"
            ) from exc

    def _ensure_installed(self, source_lang: str, target_lang: str) -> None:
        """Make sure a direct or pivotable package path is installed, downloading if needed."""
        import argostranslate.package

        with _install_lock:
            installed = argostranslate.package.get_installed_packages()
            if any(p.from_code == source_lang and p.to_code == target_lang for p in installed):
                return

            if self._install_pair(source_lang, target_lang):
                return

            # Fall back to pivoting through English — install each leg.
            installed_any = False
            if source_lang != _PIVOT:
                installed_any |= self._install_pair(source_lang, _PIVOT, required=True)
            if target_lang != _PIVOT:
                installed_any |= self._install_pair(_PIVOT, target_lang, required=True)
            if not installed_any:
                raise TranslationError(
                    f"No translation package available for '{source_lang}' -> '{target_lang}'"
                )

    @staticmethod
    def _install_pair(from_code: str, to_code: str, required: bool = False) -> bool:
        import argostranslate.package

        installed = argostranslate.package.get_installed_packages()
        if any(p.from_code == from_code and p.to_code == to_code for p in installed):
            return True

        argostranslate.package.update_package_index()
        available = argostranslate.package.get_available_packages()
        pkg = next(
            (p for p in available if p.from_code == from_code and p.to_code == to_code),
            None,
        )
        if pkg is None:
            if required:
                raise TranslationError(f"No translation package for '{from_code}' -> '{to_code}'")
            return False

        logger.info("Downloading translation package %s -> %s", from_code, to_code)
        download_path = pkg.download()
        argostranslate.package.install_from_path(download_path)
        return True
