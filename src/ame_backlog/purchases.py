"""Purchase parsing, provenance and accounting, independent of the UI."""

import json
import re
from dataclasses import dataclass
from hashlib import sha256

GIFTS = ("Personal", "Gift sent", "Gift received")
LIMIT = 256 * 1024
MAX_ROWS = 500
MAX_LINE = 2048
MAX_AMOUNT = 2**63 - 1
NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?"
MONEY = rf"(?:(?:PHP|₱)\s*)?(?P<number>{NUMBER})(?:\s*PHP\b)?"
PRICE = re.compile(rf"-\s*{MONEY}(?=$|\s|[\[(;])", re.IGNORECASE)
GIFT = re.compile(r"\bgift[\s_-]+(sent|received)\b", re.IGNORECASE)
DLC = re.compile(r"\bdlc\b", re.IGNORECASE)


def normalized(text):
    return " ".join(text.casefold().split())


def fingerprint(*parts):
    return sha256(json.dumps(parts, ensure_ascii=True).encode("ascii")).hexdigest()


def amount(text: str) -> int | None:
    if not text.strip():
        return None
    match = re.fullmatch(MONEY, text.strip(), re.IGNORECASE)
    if not match:
        raise ValueError("Enter a nonnegative PHP amount with at most two decimal places, or blank.")
    pesos, _, cents = match["number"].replace(",", "").partition(".")
    pesos = pesos.lstrip("0") or "0"
    if len(pesos) > 17 or (value := int(pesos) * 100 + int(cents.ljust(2, "0"))) > MAX_AMOUNT:
        raise ValueError("PHP amount is too large.")
    return value


def php(value: int | None) -> str:
    return "Unknown" if value is None else f"PHP {value // 100:,}.{value % 100:02d}"


@dataclass(frozen=True)
class Line:
    raw: str
    title: str
    cents: int | None = None
    annotations: str = ""
    gift: str = GIFTS[0]
    kind: str = "Game"
    error: str = ""

    @property
    def match(self):
        return fingerprint(normalized(self.title), self.cents) if not self.error else None


def parse_line(raw: str) -> Line:
    matches = list(PRICE.finditer(raw))
    if matches:
        match = matches[-1]
        title, annotations = raw[:match.start()].strip(), raw[match.end():].strip()
        if title and not re.search(r"-\s*(?:PHP|₱)?$", title, re.IGNORECASE):
            directions = {m[1].lower() for m in GIFT.finditer(annotations)}
            gift = f"Gift {next(iter(directions))}" if len(directions) == 1 else GIFTS[0]
            kind = "DLC" if DLC.search(annotations) else "Game"
            try:
                cents = amount(match["number"])
            except ValueError as error:
                return Line(raw, title, annotations=annotations, gift=gift, kind=kind, error=str(error))
            return Line(raw, title, cents, annotations, gift, kind,
                        "Conflicting gift annotations; select a direction." if len(directions) > 1 else "")
    return Line(raw, raw, error="Expected a title followed by a hyphen and a PHP amount.")


def parse_list(text: str) -> tuple[str, list[Line]]:
    text = text.removeprefix("\ufeff")
    if len(text.encode("utf-8")) > LIMIT:
        raise ValueError("Purchase list exceeds 256 KiB.")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Enter at least one purchase row.")
    if len(lines) > MAX_ROWS or any(len(line) > MAX_LINE or "\0" in line for line in lines):
        raise ValueError("Use at most 500 rows, each at most 2,048 characters and without NULs.")
    return fingerprint(*(normalized(line) for line in lines)), [parse_line(line) for line in lines]


@dataclass(frozen=True)
class Purchase:
    list_hash: str
    occurrence: int
    raw: str
    title: str
    cents: int | None
    annotations: str
    gift: str
    kind: str
    game_id: int | None = None
    parent_id: int | None = None

    def fingerprints(self):
        return {fingerprint("raw", normalized(self.raw)),
                parse_line(self.raw).match, fingerprint(normalized(self.title), self.cents)} - {None}


@dataclass(frozen=True)
class Resolution:
    title: str
    cents: int | None
    annotations: str
    gift: str
    kind: str
    game_id: int | None = None
    parent_id: int | None = None
    create: bool = False
    keep_overlap: bool = False
    skip: bool = False

    @classmethod
    def from_line(cls, line):
        return cls(line.title, line.cents, line.annotations, line.gift, line.kind)

    def purchase(self, list_hash, occurrence, line):
        return Purchase(list_hash, occurrence, line.raw, self.title, self.cents,
                        self.annotations, self.gift, self.kind, self.game_id, self.parent_id)


def spending(purchases):
    personal = sent = unknown = 0
    for row in purchases:
        if row.gift == "Gift received":
            continue
        if row.cents is None:
            unknown += 1
        elif row.gift == "Gift sent":
            sent += row.cents
        else:
            personal += row.cents
    return personal + sent, personal, sent, unknown
