"""Serbian for the contract check: Latin with or without diacritics, and Cyrillic.

`fold` writes a text in plain lower-case Latin letters, one letter for each letter of the original. The patterns
are matched on the folded text and, because the positions are the same, the quote is cut from the contract as it
is written. Ekavian only."""

# ruff: noqa: E501

import re
from collections.abc import Callable
from functools import lru_cache
from typing import Any

_ONE = str.maketrans(
    "абвгдежзијклмнопрстћуфхцчшђљњџčćšžǆǳ",
    "abvgdezzijklmnoprstcufhccsđǉǌǆccszǆǳ",
)


def fold(text: str) -> str:
    low = text.lower()
    if len(low) != len(text):  # a letter that becomes two when lowered would move every position after it
        low = "".join(c.lower() if len(c.lower()) == 1 else c for c in text)
    return low.translate(_ONE)


@lru_cache(maxsize=512)
def W(pattern: str) -> str:
    """A pattern for folded Serbian: lj, nj and dž are one letter in Cyrillic, đ is often typed dj or d. A stem
    cut after n or l (primen\\w+) also has to meet that one letter (primenjuje)."""
    for two, one in (("lj", "ǉ"), ("nj", "ǌ"), ("dz", "ǆ")):
        pattern = pattern.replace(two, f"(?:{two}|{one})")
    pattern = re.sub(
        r"(?<!\\)([nl])(?=\\w|[|)\[]|$)", lambda m: f"[{m[1]}{'ǌ' if m[1] == 'n' else 'ǉ'}]", pattern
    )
    return pattern.replace("đ", "(?:đ|dj?)")


def is_serbian(folded: str) -> bool:
    words = re.findall(r"[^\W\d_]+", folded)
    common = sum(w in ("je", "se", "da", "su", "od", "za", "ce", "ili", "sa", "na", "u", "i") for w in words)
    return bool(words) and "ugovor" in folded and common / len(words) > 0.08


# Word beginnings for each kind of clause. A strong one is enough on its own: the subject cannot be another.
KEYWORDS: dict[str, list[str]] = {
    "payment": [
        "placanj",
        "platiti",
        "placa",
        "uplat",
        "faktur",
        "racun",
        "avans",
        "cena",
        "cenu",
        "cene",
        "valut",
    ],
    "delivery": ["isporu", "dostav", "transport", "prevoz", "utovar", "istovar", "otprem", "preuziman"],
    "title": ["pravo svojin", "prava svojin", "pravo vlasnist", "prelazak rizik", "rizik slucajn"],
    "warranty": ["nedosta", "reklamacij", "vidljiv", "skriven", "kvalitet"],
    "inspection": ["prijem robe", "kvantitativn", "kvalitativn", "zapisnik", "pregled"],
    "liability": ["odgovornost", "odgovara za", "naknad", "stetu", "stete", "izmakl"],
    "indemnity": ["obestet"],
    "penalty": ["kazn", "zakasnjenj", "docnj", "kasnjenj"],
    "termination": ["raskid", "raskin", "otkaz"],
    "term": ["trajanj", "vazenj", "produzav", "produzen", "obnavlj", "stupa na snagu", "zakljucuje se na"],
    "price_change": ["promena cen", "promenu cen", "promene cen", "promeni cen", "izmena cen", "korekcij"],
    "governing_law": ["merodavn", "zakon", "primenjuj", "primenjiv"],
    "jurisdiction": ["nadlezn", "sporov", "sporn", "arbitraz", "sporazumno"],
    "confidentiality": ["poslovna tajn", "poslovnu tajn", "poslovne tajn"],
    "ip": ["intelektualn", "autorsk", "patent", "zig"],
    "data": ["podataka o licnosti", "podatke o licnosti", "licni podac", "licnih podat"],
    "sanctions": ["sankcij", "izvozna kontrola", "kontrola izvoza", "korupcij"],
    "force_majeure": ["nepredvidiv", "vanredn", "oslobađ"],
    "assignment": ["ustupi", "ustupanj", "podizvođac", "podizvođen", "prenos prava"],
    "subscription": ["pretplat", "dostupnost", "odrzavanj"],
}
STRONG: dict[str, list[str]] = {
    "warranty": ["garancij", "garantn", "saobraznost"],
    "liability": [
        "ne odgovara za",
        "odgovornost je ogranicen",
        "ogranicenje odgovornosti",
        "ukupna odgovornost",
    ],
    "penalty": ["ugovorna kazn", "ugovornu kazn", "ugovorne kazn", "penal"],
    "governing_law": ["merodavno pravo"],
    "jurisdiction": ["nadlezan je", "nadlezni sud", "privredni sud", "privrednog suda", "arbitraz"],
    "confidentiality": ["poverlj"],
    "sanctions": ["sankcij", "embargo"],
    "force_majeure": ["visa sil", "vise sil", "visu sil", "visom sil", "visoj sil", "vis maior", "vis major"],
    "assignment": ["ustupanje ugovora", "preneti prava", "prenese prava", "preneti ugovor"],
}


def _stems(words: dict[str, list[str]]) -> dict[str, re.Pattern]:
    return {k: re.compile(r"\b(?:" + "|".join(W(w) for w in v) + ")") for k, v in words.items()}


_KEY, _STRONG = _stems(KEYWORDS), _stems(STRONG)


def hits(kind: str, folded: str) -> int:
    """How strongly a text speaks about a kind of clause; 2 is enough."""
    strong = _STRONG.get(kind)
    return len(_KEY[kind].findall(folded)) + 2 * (len(strong.findall(folded)) if strong else 0)


_NUM_WORDS = {
    "jedan": 1, "jedna": 1, "jedne": 1, "jednu": 1, "dva": 2, "dve": 2, "tri": 3, "cetiri": 4, "pet": 5, "sest": 6,
    "sedam": 7, "osam": 8, "deset": 10, "dvanaest": 12, "cetrnaest": 14, "petnaest": 15, "dvadeset": 20,
    "trideset": 30, "sezdeset": 60, "devedeset": 90, "sto dvadeset": 120, "devet": 9, "jedanaest": 11,
    "trinaest": 13, "sesnaest": 16, "sedamnaest": 17, "osamnaest": 18, "devetnaest": 19, "cetrdeset": 40,
    "pedeset": 50, "sedamdeset": 70, "osamdeset": 80, "sto": 100, "sto osamdeset": 180,
}  # fmt: skip
_TENS = [w for w, n in _NUM_WORDS.items() if 20 <= n < 100 and n % 10 == 0]
_NUM_WORDS |= {
    f"{ten}{link}{one}": _NUM_WORDS[ten] + n
    for ten in _TENS
    for one, n in list(_NUM_WORDS.items())
    if n < 10
    for link in (" ", " i ")
}
_N = r"(?P<n>\d{1,3}|" + "|".join(sorted(_NUM_WORDS, key=len, reverse=True)) + r")\b(?:\s*\([^)\n]{1,30}\))?"
_UNIT = W(
    r"\s*(?:kalendarsk\w+\s+|radn\w+\s+|bankarsk\w+\s+)?(?P<u>dan(?:a|i)?|cas(?:a|ova)?|sat(?:a|i)?|nedelj\w+|mesec\w*|godin\w*)\b"
)
DAYS = _N + _UNIT


def _num(token: str) -> int:
    return int(token) if token.isdigit() else _NUM_WORDS[token]


def in_days(m: re.Match) -> float:
    n, u = _num(m.group("n")), m.group("u")
    each = {"d": 1, "c": 1 / 24, "s": 1 / 24, "n": 7, "m": 30, "g": 365}[u[0]]
    return n * each


# Countries as they appear after "pravo" or "zakon", and the name the approved list uses.
_LAWS = [
    (W(r"republik\w+ srpsk"), "Republika Srpska (Bosnia and Herzegovina)"),
    (r"srbij|srpsk", "Serbia"), (r"crn\w+ gor|crnogorsk", "Montenegro"), (r"bosn", "Bosnia and Herzegovina"),
    (r"severn\w+ makedonij|makedonsk", "North Macedonia"), (r"hrvatsk", "Croatia"), (r"sloveni|slovenack", "Slovenia"),
    (W(r"mađarsk"), "Hungary"), (r"nemack|nemacke", "Germany"), (r"austrij", "Austria"), (r"svajcarsk", "Switzerland"),
    (r"englesk", "England"), (r"italij", "Italy"), (r"francusk", "France"), (r"holand|nizozem", "Netherlands"),
    (r"bugarsk", "Bulgaria"), (r"rumun", "Romania"), (r"grck", "Greece"), (r"tursk", "Turkey"), (W(r"poljsk"), "Poland"),
    (r"kin[aeu]\b|kinesk", "China"), (r"rusk|rusij", "Russia"), (r"emirat|dubai", "United Arab Emirates"),
]  # fmt: skip
_CITIES = {
    "beogradu": "Beograd", "novom sadu": "Novi Sad", "nisu": "Niš", "kragujevcu": "Kragujevac", "subotici": "Subotica",
    "cacku": "Čačak", "pancevu": "Pančevo", "zrenjaninu": "Zrenjanin", "valjevu": "Valjevo", "kraljevu": "Kraljevo",
    "uzicu": "Užice", "leskovcu": "Leskovac", "somboru": "Sombor", "smederevu": "Smederevo", "sapcu": "Šabac",
    "pozarevcu": "Požarevac", "zajecaru": "Zaječar", "becu": "Beč", "cirihu": "Cirih", "parizu": "Pariz",
    "londonu": "London", "sremskoj mitrovici": "Sremska Mitrovica",
}  # fmt: skip
EN_CITY = {"Beograd": "belgrade", "Niš": "nis", "Beč": "vienna", "Cirih": "zurich", "Pariz": "paris"}
CISG = W(r"(?:cisg|beck\w+ konvencij\w*|konvencij\w+[^.]{0,80}međunarodn\w+ (?:kupo)?prodaj\w*)")
CAP = W(
    r"ne moze (?:preci|biti vec|iznositi vise)|ne prelazi|ogranicen\w* (?:je )?(?:na|do|iznosom)|najvise (?:do )?\d|najvise do|do najvise|maksimaln|ne vise od|ukupno do"
)


def _names(text: str, pos: int, limit: int = 2) -> str:
    """The capitalised words of a place name that starts at pos."""
    out = []
    for m in re.finditer(r"\s*([^\W\d_]+)", text[pos : pos + 60]):
        if not m.group(1)[0].isupper() or len(out) == limit or (out and "\n" in m.group(0)):
            break
        out.append(m.group(1))
        if not re.match(r"\s+[^\W\d_]", text[pos + m.end() :]):
            break
    return " ".join(out)


def _city(name: str) -> str:
    return _CITIES.get(fold(name), name)


def facts(text: str, folded: str, types: list[str], add: Callable[[str, Any, re.Match], None], quote) -> None:
    """The same facts as the English reading, found in Serbian. `add` files a fact under a kind."""

    def each(pattern: str):
        return re.finditer(W(pattern), folded)

    def around(m: re.Match) -> str:
        return fold(quote(m))

    seen = set()
    if "payment" not in types:  # a payment term that stands in a clause about something else
        term = r"(?:rok\w* placanja|placanj\w* (?:je )?odlozen\w*|odlozen\w* placanj\w*|valut\w* placanja|valuta)"
        for m in each(rf"{term}[^.\d]{{0,40}}?{DAYS}"):
            if m.start("n") not in seen:
                seen.add(m.start("n"))
                add("payment_days", round(in_days(m)), m)
    else:
        clear = rf"(?:rok\w* (?:za )?placanja|odlozen\w*|odlo(?:g|z)\w*|valut\w*)[^.\d]{{0,40}}?{DAYS}"
        of_invoice = rf"{DAYS} (?:od|po|nakon) [^.,]{{0,40}}?(?:faktur|racun)"
        for m in each(clear):
            seen.add(m.start("n"))
            add("payment_days", round(in_days(m)), m)
        for m in each(rf"{of_invoice}"):
            if m.start("n") not in seen:
                seen.add(m.start("n"))
                add("payment_days", round(in_days(m)), m)
        for m in each(rf"(?:u roku(?: od)?|najkasnije(?: u roku od)?|nakon|po isteku)\s+{DAYS}"):
            s = around(m)
            if (
                m.start("n") not in seen
                and re.search(W(r"plat|plac|izmir"), s)
                and not re.search(W(r"isporuc|isporuk|dostav|reklam|otklon|obavest"), s)
            ):
                add("payment_days", round(in_days(m)), m)
    pct = r"(?<![\d.,])(\d{1,3})\s*(?:%|odsto|procenata)"
    ahead = r"(?:avans\w*|unapred|predracun\w*|predujam)"
    found = False
    for m in each(rf"{pct}[^.%]{{0,40}}?{ahead}|{ahead}[^.%]{{0,60}}?{pct}"):
        add("advance_pct", int(m.group(1) or m.group(2)), m)
        found = True
    if not found:
        for m in each(rf"(?<!bez ){ahead}"):
            add("advance_pct", None, m)
            break
    for m in each(
        r"(\d+(?:[.,]\d+)?)\s*(%|‰|odsto|promil\w*)[^.]{0,60}?(dnevno|(?:po|za|svak\w+|na) (?:\w+ )?dan\w*|nedeljno|mesecno|mesec\w*|godisnj\w+)"
    ):
        value = float(m.group(1).replace(",", "."))
        if m.group(2) == "‰" or m.group(2).startswith("promil"):
            value /= 10
        unit = {"n": "week", "m": "month", "g": "year"}.get(m.group(3)[0], "day")
        if m.group(3).startswith("na "):
            unit = "day"
        add("rate", {"pct": round(value, 4), "unit": unit}, m)
    for m in re.finditer(CAP, folded):
        add("cap", True, m)
    for m in each(r"neogranicen\w*|bez (?:ikakvog |bilo kakvog )?ogranicenja"):
        add("unlimited", True, m)
    for m in each(rf"{pct}\s*(?:od )?(?:ukupn\w+ )?(?:ugovoren\w+ )?(?:vrednost|cen|iznos)"):
        add("cap_pct", int(m.group(1)), m)
    if "warranty" in types:
        for m in each(rf"{DAYS}"):
            if m.group("u")[0] in "mg" and re.search(r"garan|saobrazn", around(m)):
                add("warranty_months", _num(m.group("n")) * (12 if m.group("u")[0] == "g" else 1), m)
        for m in each(
            r"bez (?:ikakve |bilo kakve )?garancij\w*|ne daje [^.]{0,30}garancij\w*|viđeno[ -]+kupljeno"
        ):
            add("warranty_disclaimed", True, m)
    if {"warranty", "inspection", "termination", "term"} & set(types):
        for m in each(rf"(?:u roku(?: od)?|najkasnije(?: u roku od)?)\s+{DAYS}"):
            if re.search(W(r"prigovor|reklam|obavest|prijav|primedb|otkaz|raskid|raskin"), around(m)):
                add("notice_days", {"days": in_days(m), "types": list(types)}, m)
    for m in each(
        r"automatski[^.]{0,30}(?:produz|obnavlj|obnov)\w*|(?:produz|obnavlj|obnov)\w*[^.]{0,30}automatski|precutno[^.]{0,30}(?:produz|obnavlj|obnov)\w*|smatra(?:ce)? se [^.]{0,30}(?:produzen|obnovljen)\w*"
    ):
        add("renewal", True, m)
    for m in each(
        rf"{DAYS}\s*(?:pre isteka|unapred)|otkazn\w+ rok\w*[^.]{{0,40}}?{DAYS.replace('?P<n>', '?P<n2>').replace('?P<u>', '?P<u2>')}"
    ):
        if m.group("n"):
            add("renewal_notice_days", round(in_days(m)), m)
        else:
            unit = {"d": 1, "n": 7, "m": 30, "g": 365}.get(m.group("u2")[0], 0)
            add("renewal_notice_days", _num(m.group("n2")) * unit, m)
    if {"warranty", "inspection", "delivery"} & set(types):
        for m in each(
            r"smatra(?:ce|\s+ce)? se[^.]{0,80}?(?:prihvacen|primljen|uredn|ispravn|bez nedostat|saglas)\w*|ce se smatrati[^.]{0,60}?(?:prihvacen|primljen|uredn|ispravn)\w*"
        ):
            before = [*re.finditer(W(DAYS), folded[max(0, m.start() - 160) : m.start()])]
            near = before[-1] if before else re.search(W(DAYS), folded[m.start() : m.end() + 120])
            add("deemed_acceptance", round(in_days(near)) if near else True, m)
    law = False
    for m in each(
        r"(?:merodavn\w+|primen\w+|tumac\w+|regulis\w+|vazi\w*|podleze)[^.]{0,120}|(?:zakon\w*|prav\w+|propis\w*)[^.]{0,60}(?:primenj|merodavn)[^.]{0,60}"
    ):
        s = m.group(0)
        if not re.search(r"\bprav|\bzakon|\bpropis", s):
            continue
        for stem, name in _LAWS:
            if re.search(
                rf"\b(?:prav\w*|zakon\w*|propis\w*)\b[^.]{{0,60}}?\b(?:{stem})|\b(?:{stem})\w*\s+(?:prav|zakon|propis)",
                s,
            ):
                add("law", name, m)
                law = True
                break
        if law:
            break
    if not law:
        for m in each(r"(?:primen\w+|regulis\w+|vazi\w*)[^.]{0,120}zakon\w* o obligacionim odnosima"):
            add("law", "Serbia (Zakon o obligacionim odnosima)", m)
            break
    for m in each(
        rf"(?:iskljuc\w+|ne primenj\w+|nece se primenj\w+|nece primenj\w+)[^.]{{0,160}}{CISG}|{CISG}[^.]{{0,160}}(?:iskljuc\w+|ne primenj|nece (?:se )?primenj)"
    ):
        add("cisg_excluded", True, m)
    for m in re.finditer(CISG, folded):
        add("cisg_mentioned", True, m)
    courts = False
    if not re.search(r"arbitraz", folded):
        for m in each(r"\bsud\w*\s+(?:stvarne nadleznosti\s+)?u\s+"):
            place = _names(text, m.end())
            if place:
                add("forum", {"kind": "courts", "place": _city(place)}, m)
                courts = True
        if not courts:
            for m in each(r"nadlez\w*[^.]{0,60}\bsud\w*|\bsud\w*[^.]{0,60}nadlez\w*"):
                add("forum", {"kind": "courts", "place": ""}, m)
                break
    else:
        for m in each(r"arbitraz\w*"):
            seat = re.search(W(r"(?:sedist\w+|mest\w+)[^.]{0,60}?\bu\s+"), folded)
            add(
                "forum",
                {
                    "kind": "arbitration",
                    "place": _city(_names(text, seat.end())) if seat else "",
                    "rules": "",
                },
                m,
            )
            break
    for m in each(
        r"pridrzaj\w*[^.]{0,30}svojin\w*|zadrzav\w*[^.]{0,30}(?:svojin|vlasnist)\w*|(?:svojin|vlasnist)\w*[^.]{0,80}(?:do|nakon|po|tek)[^.]{0,30}(?:isplat|placanj|uplat)\w*|do (?:potpune |konacne )?isplate[^.]{0,80}(?:svojin|vlasnist|vlasnik)\w*"
    ):
        add("retention_of_title", True, m)
