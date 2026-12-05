"""Normalize Argos Translate's European Portuguese output to Brazilian Portuguese.

Argos Translate only ships a single generic 'pt' language package, trained
on data that skews European Portuguese (tu-form verbs, PT-only vocabulary).
There's no separate offline pt-BR model available, so instead of adding a
second heavy ML dependency we apply a best-effort, dictionary-based
normalization pass: common "tu"-conjugated verbs are rewritten to their
"você" (3rd person) form, and a handful of well-known PT-only words are
swapped for their Brazilian equivalents.

This is a heuristic, not a grammar engine — it won't catch every tu-form
verb or regional expression, but it fixes the most common, high-frequency
patterns that make translated text read as noticeably European.
"""

import re

# "tu" conjugation -> "você"/3rd-person form, for the most common verbs.
# Ordered dict-like list so longer/more specific keys can be matched first
# if ever needed; currently all keys are disjoint whole words.
_VERB_FORMS: dict[str, str] = {
    "estás": "está",
    "és": "é",
    "tens": "tem",
    "queres": "quer",
    "podes": "pode",
    "vais": "vai",
    "fazes": "faz",
    "dizes": "diz",
    "sabes": "sabe",
    "vês": "vê",
    "deves": "deve",
    "achas": "acha",
    "gostas": "gosta",
    "precisas": "precisa",
    "ficas": "fica",
    "estavas": "estava",
    "eras": "era",
    "tinhas": "tinha",
    "dás": "dá",
    "vens": "vem",
}

# Common European-Portuguese vocabulary -> Brazilian-Portuguese equivalent.
_VOCABULARY: dict[str, str] = {
    "autocarro": "ônibus",
    "autocarros": "ônibus",
    "comboio": "trem",
    "comboios": "trens",
    "ecrã": "tela",
    "ecrãs": "telas",
    "telemóvel": "celular",
    "telemóveis": "celulares",
    "pequeno-almoço": "café da manhã",
    "frigorífico": "geladeira",
    "casa de banho": "banheiro",
    "rapariga": "garota",
    "raparigas": "garotas",
}

# "tu" pronoun -> "você" (skip "tu" as part of a longer word via \b).
_PRONOUN: dict[str, str] = {
    "tu": "você",
    "contigo": "com você",
}

_ALL_REPLACEMENTS = {**_VERB_FORMS, **_VOCABULARY, **_PRONOUN}

# Longest keys first so multi-word phrases (e.g. "casa de banho") match
# before any of their individual words would.
_ALTERNATIVES = "|".join(re.escape(k) for k in sorted(_ALL_REPLACEMENTS, key=len, reverse=True))
_PATTERN = re.compile(r"\b(" + _ALTERNATIVES + r")\b", re.IGNORECASE)


def _replace(match: re.Match[str]) -> str:
    original = match.group(0)
    replacement = _ALL_REPLACEMENTS[original.lower()]
    if original[0].isupper():
        replacement = replacement[0].upper() + replacement[1:]
    return replacement


def to_pt_br(text: str) -> str:
    """Rewrite common European-Portuguese patterns in *text* to Brazilian forms."""
    if not text:
        return text
    return _PATTERN.sub(_replace, text)
