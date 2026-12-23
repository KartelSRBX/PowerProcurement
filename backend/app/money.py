"""How an amount is written in a letter or a PDF."""


def money(value: float, lang: str, digits: int = 2) -> str:
    """1.234,50 in Serbian, 1,234.50 in English."""
    text = f"{value:,.{digits}f}"
    return text.translate(str.maketrans(",.", ".,")) if lang == "sr" else text
