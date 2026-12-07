"""A conservative, dependency-free checker for short English policy answers."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys
import unicodedata


@dataclass(frozen=True)
class Evidence:
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Verdict:
    claim: str
    start: int
    end: int
    verdict: str
    reason: str
    evidence: list[Evidence]


def segments(text: str) -> list[Evidence]:
    """Keep exact offsets; split sentences, semicolons and newline-separated bullets.

    Decimal points are preserved. Conjunctions stay together because blindly
    splitting 'if ... and ...' would lose the policy's conditions.
    """
    result = []
    boundary = r"[!?;]+|(?<!\d)\.(?!\d)|(?<=\d)\.(?!\d)|\n+"
    start = 0
    for match in list(re.finditer(boundary, text)) + [None]:
        end = match.start() if match else len(text)
        fragment = text[start:end]
        leading = re.match(r"\s*(?:[-*•]\s+|\d+[.)]\s+)?", fragment).end()
        left, right = start + leading, end
        while right > left and text[right - 1].isspace():
            right -= 1
        if right > left:
            result.append(Evidence(text[left:right], left, right))
        if match:
            start = match.end()
    return result


def tokens(text: str) -> tuple[str, ...]:
    """Normalize typography and common contractions, preserving word order.

    No stopword removal: 'only', 'not', 'may' and 'must' affect meaning.
    """
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    for short, expanded in {
        "cannot": "can not", "can't": "can not", "won't": "will not",
        "don't": "do not", "doesn't": "does not", "isn't": "is not",
        "aren't": "are not", "mustn't": "must not", "shouldn't": "should not",
    }.items():
        text = re.sub(r"\b" + re.escape(short) + r"\b", expanded, text)
    # Currency, comparisons and internal punctuation remain meaningful tokens.
    return tuple(re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+(?:'[^\W\d_]+)?|[^\w\s]", text))


def _numeric_conflict(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """Only a single changed value in an otherwise identical statement.

    Range inequalities are not generally contradictions (within 10 days can
    also be within 30 days). Restrict to explicit equality-style wording.
    """
    if len(a) != len(b) or "exactly" not in a:
        return False
    differences = [(x, y) for x, y in zip(a, b) if x != y]
    return len(differences) == 1 and all(
        re.fullmatch(r"\d+(?:\.\d+)?", x) for x in differences[0]
    )


def _negation_conflict(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    # Avoid broad 'not' stripping: 'not only', nested negation, and conditionals
    # are outside this deliberately small rule.
    unsafe = {"if", "unless", "except", "only", "and", "or", "but", "all", "every"}
    if unsafe.intersection(a + b):
        return False
    if sorted((a.count("not"), b.count("not"))) != [0, 1]:
        return False
    negative = a if "not" in a else b
    i = negative.index("not")
    if i == 0 or negative[i - 1] not in {"is", "are", "can", "will", "do", "does"}:
        return False
    return tuple(x for x in a if x != "not") == tuple(x for x in b if x != "not")


def _similarity(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    """Jaccard overlap retrieves context, never establishes support."""
    ignored = {"a", "an", "the", "is", "are", "to", "of", "in", "you", "we"}
    left, right = set(a) - ignored, set(b) - ignored
    return len(left & right) / len(left | right) if left | right else 0.0


def check(reference: str, answer: str) -> dict:
    """Return JSON-compatible verdicts and exact source offsets.

    Supported means a whole normalized statement matches, not semantic proof.
    Not supported means this checker cannot establish support, not 'false'.
    """
    if not isinstance(reference, str) or not isinstance(answer, str):
        raise TypeError("reference and answer must be strings")
    sources = [(span, tokens(span.text)) for span in segments(reference)]
    if not sources:
        raise ValueError("reference must contain at least one statement")
    claims = segments(answer)
    if not claims:
        raise ValueError("answer must contain at least one statement")
    results = []
    for claim in claims:
        words = tokens(claim.text)
        matches = [s for s, t in sources if words == t]
        conflicts = [s for s, t in sources if _negation_conflict(words, t) or _numeric_conflict(words, t)]
        if matches and conflicts:
            verdict, reason, evidence = (
                "not_supported", "The reference contains both a matching statement and a detected conflict; review it manually.",
                matches + conflicts,
            )
        elif matches:
            verdict, reason, evidence = "supported", "Matches a complete reference statement after case, typography and contraction normalization.", matches
        elif conflicts:
            verdict, reason, evidence = "contradicted", "An otherwise identical reference statement has opposite negation or a different exact numeric value.", conflicts
        else:
            ranked = sorted(sources, key=lambda item: _similarity(words, item[1]), reverse=True)
            evidence = [ranked[0][0]] if _similarity(words, ranked[0][1]) >= 0.25 else []
            verdict = "not_supported"
            reason = (
                "Related wording found, but it does not establish the whole claim. The quote is context, not supporting evidence."
                if evidence else "No matching reference statement found. This does not mean the claim is false."
            )
        results.append(Verdict(claim.text, claim.start, claim.end, verdict, reason, evidence))
    counts = Counter(r.verdict for r in results)
    if counts["supported"] == len(results):
        overall = "supported"
    elif counts["supported"]:
        overall = "mixed"
    elif counts["contradicted"] == len(results):
        overall = "contradicted"
    else:
        overall = "not_supported"
    return {"overall": overall, "counts": {label: counts[label] for label in
            ("supported", "not_supported", "contradicted")},
            "claims": [asdict(r) for r in results]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="UTF-8 reference file")
    parser.add_argument("--answer", type=Path, help="UTF-8 answer file")
    parser.add_argument("--demo", action="store_true", help="run the included examples")
    args = parser.parse_args(argv)
    if args.demo and (args.reference or args.answer):
        parser.error("use --demo or --reference with --answer, not both")
    if not args.demo and not (args.reference and args.answer):
        parser.error("provide --demo or both --reference and --answer")
    try:
        if args.demo:
            cases = json.loads((Path(__file__).parent / "examples" / "cases.json").read_text(encoding="utf-8"))
            output = [{"name": case["name"], **check(case["reference"], case["answer"])} for case in cases]
        else:
            output = check(args.reference.read_text(encoding="utf-8"), args.answer.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
