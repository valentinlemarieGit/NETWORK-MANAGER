"""Nettoyage des textes saisis dans les formulaires."""


def required(value: str | None) -> str:
    """Supprime les espaces superflus : «  Site   Albi » -> « Site Albi »."""
    return " ".join((value or "").split())


def optional(value: str | None) -> str | None:
    """Texte libre facultatif : une saisie vide est enregistrée comme NULL."""
    cleaned = (value or "").strip()
    return cleaned or None
