"""Render and check commentary written against the fact list.

The writer, a person or a language model, gets the fact list and returns
prose in which every figure is a reference: ``{m.rev.var|abs}``. Code puts the
numbers in (``|abs`` drops the sign, ``|n`` drops the unit word). Before it does, the text has to pass these rules:

R1  every reference names a fact that exists;
R2  the text contains no figure of its own;
R3  the sentence mentions what the fact is about, and a budget or target
    figure sits next to the word "budget" or "target";
R4  the words next to a figure agree with the way the fact points, and an
    unsigned figure (``|abs``) has such a word next to it;
R5  a figure for the month is not presented as a year-to-date or full-year one;
R6  no "half", "double" or similar words that state a quantity without a fact;
R7  the executive summary stays within the playbook's 250 words;
R8  a cited business note exists, and the sentence is about the note's subject;
R9  every section of the pack is present;
R10 a sentence that gives a reason ("because", "after", "due to") cites a note;
R11 a sentence that says something went up or down, or was better or worse,
    carries a figure or a note.

These rules check what a sentence says about a number, and that a stated cause
points at a note from the business. They cannot check that the note is true, or
catch a claim worded to avoid them. That is what the reviewer is for.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .facts import FactBook, PERIOD_TERMS

REFERENCE = re.compile(r"\{([a-z0-9_.\-]+)((?:\|[a-z]+)*)\}")
ALLOWED = re.compile(r"Client \d\d|Vendor \d\d|Leverancier \d\d|FY\d{4}|\b20\d\d\b|\bQ[1-4]\b|\bH[12]\b|\bD\d\d\b"
                     r"|\b9\+3\b|HBS-[A-Z]{2}|\bF\d{3}\b|\bEX-\d{3}\b|\bN\d\d\b")
UP = {"above", "over", "higher", "up", "more", "rose", "risen", "rise", "increase", "increased", "exceeded",
      "ahead", "added", "adding", "adds", "gain", "gained", "grew", "lifted", "raised", "overspend",
      "overspent", "overrun", "contributed", "surplus"}
DOWN = {"below", "under", "lower", "down", "less", "fewer", "fell", "fallen", "fall", "decrease", "decreased", "behind",
        "reduced", "reducing", "reduces", "took", "takes", "taking", "lost", "short", "shortfall", "cut",
        "removed", "subtracted", "deficit"}
GOOD = {"favourable", "favorable", "better", "saving", "savings", "saved", "improved", "improvement", "helped"}
BAD = {"unfavourable", "unfavorable", "worse", "adverse", "overspend", "overspent", "overrun", "shortfall",
       "hurt", "missed", "deficit"}
QUANTITY_WORDS = re.compile(r"\b(half|halved|double|doubled|twice|triple|tripled|thirds?|quarter of|percent|"
                            r"per cent|dozens?|hundreds?|thousands?|millions?)\b", re.I)
CAUSE = re.compile(r"\b(because|due to|owing to|driven by|as a result|caused by|thanks to|after|following)\b", re.I)
NOTE = re.compile(r"\bN\d\d\b")
REACH = 6          # how many words away a direction word may sit from its figure


@dataclass
class Finding:
    rule: str
    line: int
    message: str

    def as_row(self) -> dict:
        return {"rule": self.rule, "line": self.line, "message": self.message}


def _mentions(text: str, term: str) -> bool:
    if term.startswith("="):                      # exact case, for acronyms such as IT
        return re.search(rf"(?<![A-Za-z]){re.escape(term[1:])}(?![A-Za-z])", text) is not None
    return re.search(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", text, re.I) is not None


def _sentences(text: str):
    """(line number, sentence) with references kept whole. Headings and HTML comments are skipped."""
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        shielded = REFERENCE.sub(lambda m: m.group(0).replace(".", "\x00"), line)
        for part in re.split(r"(?<=[.!?])\s+", shielded):
            part = part.replace("\x00", ".").strip()
            if part:
                yield number, part


def _nearest(words: list[str], index: int, families: tuple[set, set]) -> str:
    """Which family the closest matching word belongs to: 'first', 'second' or ''."""
    best, verdict = REACH + 1, ""
    for i, word in enumerate(words):
        distance = abs(i - index)
        if 0 < distance < best or (distance == best and i > index):
            if word in families[0] or word in families[1]:
                best, verdict = distance, "first" if word in families[0] else "second"
    return verdict if best <= REACH else ""


def check(text: str, book: FactBook, notes: list[dict] | None = None, sections: tuple = (),
          month_name: str = "", summary_heading: str = "Executive summary") -> list[Finding]:
    found: list[Finding] = []
    month_terms = ["month", "monthly"] + ([month_name] if month_name else [])
    notes_by_id = {n["note_id"]: n for n in notes or []}
    for name in sections:
        if not section(text, name):
            found.append(Finding("R9", 0, f"Section missing: {name}"))
    for number, sentence in _sentences(text):
        bare = REFERENCE.sub(" ", sentence)
        bare = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", bare)
        leftover = ALLOWED.sub(" ", bare)
        if re.search(r"\d", leftover):
            found.append(Finding("R2", number, f"Figure typed into the text: {leftover.strip()[:70]!r}"))
        for word in QUANTITY_WORDS.findall(leftover):
            found.append(Finding("R6", number, f"Quantity word without a fact: {word!r}"))

        tokens = re.findall(r"\{[^}]+\}|[A-Za-z][A-Za-z'\-]*", sentence)
        words = [t.lower() if not t.startswith("{") else t for t in tokens]
        cited = NOTE.findall(sentence)
        for note_id in cited:
            note = notes_by_id.get(note_id)
            if note is None:
                found.append(Finding("R8", number, f"Cited note {note_id} does not exist"))
            elif not any(_mentions(bare, w.strip()) for w in note["must_mention"].split("|")):
                found.append(Finding("R8", number, f"{note_id} is about {note['subject']}; the sentence is not"))
        if CAUSE.search(bare) and not cited:
            found.append(Finding("R10", number, "A reason is given without a business note"))
        if not cited and not REFERENCE.search(sentence) and any(w in UP | DOWN | GOOD | BAD for w in words):
            found.append(Finding("R11", number, "Says something moved or judges it, with neither a figure nor a note"))
        for match in REFERENCE.finditer(sentence):
            name, flags = match.group(1), [f for f in match.group(2).split("|") if f]
            fact = book.by_name.get(name)
            if fact is None:
                found.append(Finding("R1", number, f"No such fact: {name}"))
                continue
            if any(f not in ("abs", "n") for f in flags):
                found.append(Finding("R1", number, f"Unknown option in {match.group(0)}"))
            for group in fact.terms:
                if not any(_mentions(bare, term) for term in group):
                    options = " / ".join(t.lstrip("=") for t in group)
                    found.append(Finding("R3", number, f"{name} is used in a sentence that does not mention {options}"))
            if fact.period == "month":
                wider = [t for p in ("ytd", "fy", "q4") for g in PERIOD_TERMS[p] for t in g]
                if any(_mentions(bare, t) for t in wider) and not any(_mentions(bare, t) for t in month_terms):
                    found.append(Finding("R5", number, f"{name} is a figure for the month in a sentence about a longer period"))
            if fact.role:
                index = words.index(match.group(0))
                places = [i for i, w in enumerate(words) if w.startswith("{")]
                mine = [i for i, w in enumerate(words) if w in fact.role and abs(i - index) <= REACH
                        and min(places, key=lambda p: (abs(p - i), p < i)) == index]
                if not mine:
                    found.append(Finding("R3", number, f"{name} is a {fact.role[0]} figure; the word is not next to it"))
            if fact.direction in ("up", "down"):
                index = words.index(match.group(0))
                way = _nearest(words, index, (UP, DOWN))
                want = "first" if fact.direction == "up" else "second"
                if way and way != want:
                    found.append(Finding("R4", number, f"{name} points {fact.direction}; the words next to it say the opposite"))
                elif not way and "abs" in flags:
                    found.append(Finding("R4", number, f"{name} is shown without its sign and no word next to it says which way it points"))
                elif way and "abs" not in flags and fact.value < 0:
                    found.append(Finding("R4", number, f"{name} keeps its minus sign next to a word that already says which way it points"))
                judged = _nearest(words, index, (GOOD, BAD))
                if judged and fact.effect in ("favourable", "unfavourable") and \
                        judged != ("first" if fact.effect == "favourable" else "second"):
                    found.append(Finding("R4", number, f"{name} is {fact.effect}; the words next to it say the opposite"))
    summary = section(text, summary_heading)
    count = len(re.findall(r"\{[^}]+\}|[A-Za-z0-9][A-Za-z0-9'\-]*", summary))
    if count > 250:
        found.append(Finding("R7", 0, f"Executive summary has {count} words; the limit is 250"))
    return found


def section(text: str, heading: str) -> str:
    """The body under a level-two heading."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == heading.lower()
            continue
        if inside:
            out.append(line)
    return "\n".join(out).strip()


def render(text: str, book: FactBook, evidence: bool = True) -> str:
    """Put the figures in. With ``evidence`` each one is followed by its fact id."""
    def fill(match):
        fact = book.by_name[match.group(1)]
        flags = match.group(2).split("|")
        shown = fact.show(absolute="abs" in flags, bare="n" in flags)
        return f"{shown} [{fact.id}]" if evidence else shown
    return REFERENCE.sub(fill, text)


def used(text: str, book: FactBook) -> list:
    """The facts a text refers to, in order of first use."""
    seen, out = set(), []
    for match in REFERENCE.finditer(text):
        fact = book.by_name.get(match.group(1))
        if fact is not None and fact.name not in seen:
            seen.add(fact.name)
            out.append(fact)
    return out
