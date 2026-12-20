"""Deterministic matching and symmetric interaction retrieval."""

import csv
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).parent
DEMO = ROOT / "demo"
PRIORITY = {"unique": 0, "alias": 1, "abbreviation": 1, "synonym": 2}
NOTICE = "Research only. Missing records do not establish safety. Do not use for care decisions."


def key(value: str) -> str:
    return re.sub("[^a-z0-9]", "", value.lower())


def records(path, required):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        missing = set(required).difference(fields)
        if missing:
            raise ValueError(f"{path}: missing columns {', '.join(sorted(missing))}")
        if len(fields) != len(set(fields)):
            raise ValueError(f"{path}: duplicate column names")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path}:{reader.line_num}: inconsistent column count")
            yield {name: value.strip() for name, value in row.items()}


@dataclass(frozen=True)
class Entry:
    variant: str
    source: str
    canonical: str


class Checker:
    def __init__(self, vocabulary, interactions, words=ROOT / "words.txt"):
        self.interactions = Path(interactions)
        with Path(words).open(encoding="utf-8-sig") as stream:
            self.words = {key(line) for line in stream}
        entries = defaultdict(set)
        self.buckets = defaultdict(list)
        self.abbreviations = defaultdict(set)
        for row in records(vocabulary, ["checked_name", "source_type", "final_name"]):
            entry = Entry(row["checked_name"], row["source_type"].lower(), row["final_name"])
            name = key(entry.variant)
            if not name or not key(entry.canonical) or entry.source not in PRIORITY:
                raise ValueError(f"{vocabulary}: invalid name or source_type")
            if entry.source == "abbreviation":
                self.abbreviations[entry.variant].add(entry)
                continue
            if name not in entries:
                self.buckets[name[0], len(name)].append(name)
            entries[name].add(entry)
        self.entries = {}
        for name, variants in entries.items():
            priority = min(PRIORITY[e.source] for e in variants)
            self.entries[name] = [e for e in variants if PRIORITY[e.source] == priority]
        if not self.entries and not self.abbreviations:
            raise ValueError(f"{vocabulary}: empty vocabulary")

    @classmethod
    def demo(cls):
        return cls(DEMO / "all_drugs.csv", DEMO / "interaction_data.csv")

    def candidates(self, token, max_edits):
        if token in self.entries:
            return 0, self.entries[token]
        if token in self.words or not max_edits:
            return None, []
        best, matches = max_edits, []
        for length in range(len(token) - 1, len(token) + 2):
            for name in self.buckets.get((token[0], length), ()):
                distance = Levenshtein.distance(token, name, score_cutoff=best)
                if distance < best:
                    best, matches = distance, []
                if distance == best:
                    matches.extend(self.entries[name])
        return best, matches

    def check(self, text: str, min_length=5, max_edits=3):
        if min_length < 1 or max_edits < 0:
            raise ValueError("min_length must be positive and max_edits nonnegative")
        mentions, ambiguous, drugs, cache = [], [], {}, {}
        for match in re.finditer("[A-Za-z]+", text):
            token = match[0].lower()
            if match[0] in self.abbreviations:
                distance, choices = 0, self.abbreviations[match[0]]
            else:
                if len(token) < min_length:
                    continue
                if token not in cache:
                    cache[token] = self.candidates(token, max_edits)
                distance, choices = cache[token]
            if not choices:
                continue
            span = {
                "mention": match[0],
                "start": match.start(),
                "end": match.end(),
                "edits": distance,
            }
            names = sorted({e.canonical for e in choices})
            if len(names) > 1:
                ambiguous.append(dict(**span, candidates=names))
                continue
            entry = min(choices, key=lambda e: (PRIORITY[e.source], e.variant))
            mentions.append({**span, **asdict(entry)})
            drugs[key(entry.canonical)] = entry.canonical

        pairs = defaultdict(list)
        required = ["Drug Name", "Interacting Drug Name", "Interaction Description"]
        # Stream the reference table once. Keep only evidence for pairs in this note.
        for row in records(self.interactions, required):
            a, b = key(row["Drug Name"]), key(row["Interacting Drug Name"])
            if not a or not b:
                raise ValueError(f"{self.interactions}: empty interaction endpoint")
            pair = (a, b) if a < b else (b, a)
            if a != b and a in drugs and b in drugs:
                evidence = {
                    "description": row["Interaction Description"],
                    "severity": row.get("Severity", ""),
                }
                if evidence not in pairs[pair]:
                    pairs[pair].append(evidence)
        return {
            "notice": NOTICE,
            "settings": {"min_length": min_length, "max_edits": max_edits},
            "mentions": mentions,
            "ambiguous": ambiguous,
            "drugs": [drugs[n] for n in sorted(drugs)],
            "pairs_checked": len(drugs) * (len(drugs) - 1) // 2,
            "interactions": [
                {"drugs": [drugs[a], drugs[b]], "records": evidence}
                for (a, b), evidence in sorted(pairs.items())
            ],
        }
