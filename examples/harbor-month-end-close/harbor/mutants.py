"""Break the commentary on purpose, and count how many breaks the checker notices.

Mechanical mutants are generated from the real commentary: every figure is
typed in by hand, every direction word is flipped, every figure is swapped for
another one, and so on. Each is a mistake a writer could plausibly make.

The second list is written by hand: sentences that are wrong or unsupported in
their meaning, not in their mechanics. They are here to show where the checker
stops and a reviewer has to take over.
"""
from __future__ import annotations

import re

from . import commentary as cm

OPPOSITE = {"below": "above", "above": "below", "under": "over", "over": "under", "lower": "higher",
            "higher": "lower", "less": "more", "more": "less", "fewer": "more", "fell": "rose",
            "rose": "fell", "reduced": "added", "added": "reduced", "took": "added", "short": "ahead",
            "ahead": "short", "behind": "ahead", "down": "up", "up": "down"}
WRITTEN_BY_HAND = [
    ("unsupported cause, no trigger word", "The result for September reflects the departure of a senior consultant."),
    ("invented fact about a client", "Client 14 has confirmed a larger scope for next year."),
    ("invented statement by management", "Management expects to recover the gap in the fourth quarter."),
    ("wrong cause, real note on the same subject", "The campaign is the reason IT is where it is (N12)."),
    ("false ranking, no figure", "Revenue was the main driver of the EBITDA result."),
    ("quantity in words", "Roughly half of the gap will reverse in October."),
    ("false direction, no figure", "Delivery cost improved in September."),
    ("invented fact about next year", "The licence will not recur next year."),
    ("false direction, no figure", "Revenue fell sharply."),
    ("false superlative next to a true figure", "September EBITDA was {m.ebitda.actual}, the best month of the year."),
    ("reason without a note", "Revenue held up because clients extended their contracts."),
    ("true figure, wrong reading", "EBITDA of {m.ebitda.actual} shows the business is on plan."),
]


def _sentence_span(text: str, start: int, end: int) -> tuple[int, int]:
    left = max(text.rfind("\n", 0, start), text.rfind(". ", 0, start) + 1) + 1
    stops = [i for i in (text.find("\n", end), text.find(". ", end)) if i != -1]
    return max(left, 0), (min(stops) if stops else len(text))


def mechanical(text: str, book, notes: list[dict]) -> list[dict]:
    out = []

    def add(kind, where, mutated):
        if mutated != text:
            out.append({"kind": kind, "where": where, "text": mutated})

    facts = book.facts
    for m in cm.REFERENCE.finditer(text):
        name, flags = m.group(1), [f for f in m.group(2).split("|") if f]
        fact = book.by_name[name]
        suffix = m.group(2)

        def swap(replacement):
            return text[:m.start()] + replacement + text[m.end():]

        add("figure typed in by hand", name, swap(fact.show("abs" in flags, "n" in flags)))
        add("reference to a fact that does not exist", name, swap("{" + name + "_x" + suffix + "}"))
        other = next((f for f in facts[facts.index(fact) + 1:] + facts[:facts.index(fact)]
                      if f.unit == fact.unit and f.period == fact.period and bool(f.direction) == bool(fact.direction)
                      and f.terms != fact.terms), None)
        if other is not None:
            add("another subject's figure", name, swap("{" + other.name + suffix + "}"))
        twin = ("ytd." + name[2:]) if name.startswith("m.") else ("m." + name[4:] if name.startswith("ytd.") else "")
        if twin in book.by_name:
            add("the other period's figure", name, swap("{" + twin + suffix + "}"))
        if "abs" in flags and fact.value < 0:
            kept = "".join("|" + f for f in flags if f != "abs")
            add("sign flag dropped", name, swap("{" + name + kept + "}"))
        if "abs" in flags and fact.direction in ("up", "down"):
            a, b = _sentence_span(text, m.start(), m.end())
            tokens = list(re.finditer(r"\{[^}]+\}|[A-Za-z][A-Za-z'\-]*", text[a:b]))
            index = next(i for i, t in enumerate(tokens) if t.start() + a == m.start())
            best, target = cm.REACH + 1, None
            for i, t in enumerate(tokens):
                word, distance = t.group(0).lower(), abs(i - index)
                if word in OPPOSITE and (0 < distance < best or (distance == best and i > index)):
                    best, target = distance, t
            if target is not None and best <= cm.REACH:
                flipped = OPPOSITE[target.group(0).lower()]
                add("direction word flipped", name,
                    text[:a + target.start()] + flipped + text[a + target.end():])
    ids = [n["note_id"] for n in notes]
    for m in cm.NOTE.finditer(text):
        if m.group(0) not in ids:
            continue
        a, b = _sentence_span(text, m.start(), m.end())
        if text[:m.start()].count("<!--") > text[:m.start()].count("-->"):
            continue                                          # inside the header comment
        nxt = ids[(ids.index(m.group(0)) + 1) % len(ids)]
        add("note swapped for another note", m.group(0), text[:m.start()] + nxt + text[m.end():])
        add("note that does not exist", m.group(0), text[:m.start()] + "N99" + text[m.end():])
        if cm.CAUSE.search(text[a:b]) and len(cm.NOTE.findall(text[a:b])) == 1:
            add("reason left without its note", m.group(0),
                text[:m.start()].rstrip(" (") + text[m.end():].lstrip(")"))
    return out


def by_hand(text: str) -> list[dict]:
    """Each hand-written sentence added to the end of the financial performance section."""
    marker = "\n## Outlook"
    return [{"kind": kind, "where": sentence, "text": text.replace(marker, f"\n{sentence}\n{marker}", 1)}
            for kind, sentence in WRITTEN_BY_HAND]


def score(mutants: list[dict], book, notes: list[dict], sections: tuple, month_name: str = "") -> list[dict]:
    rows = []
    for mutant in mutants:
        findings = cm.check(mutant["text"], book, notes, sections, month_name)
        rows.append({"kind": mutant["kind"], "where": mutant["where"], "caught": "yes" if findings else "no",
                     "rules": " ".join(sorted({f.rule for f in findings}))})
    return rows
