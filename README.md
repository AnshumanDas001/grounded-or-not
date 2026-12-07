# Grounded or not

A small, conservative checker for AI answers against a reference document.
It returns a verdict for each sentence or semicolon-separated statement, with
source quotes, exact character offsets, and an explanation. Runs entirely
locally using Python's standard library: no dependencies, API keys, or paid APIs.

## Run in one command

Requires Python 3.10 or newer. From the repository directory:

```sh
python3 grounded.py --demo
```

This runs five original examples: supported, unsupported, mixed, contradicted,
and off topic. The first three satisfy the core brief.

Check your own UTF-8 files:

```sh
python3 grounded.py --reference examples/policy.txt --answer examples/answer.txt
```

Run tests:

```sh
python3 -m unittest discover -s tests -v
```

There is also a function interface:

```python
from grounded import check

result = check(
    reference="A receipt is required.",
    answer="A receipt is not required. Refunds arrive within 24 hours.",
)
print(result)
```

## What the output means

| Verdict | Meaning |
| --- | --- |
| `supported` | A complete statement matches after limited normalization. |
| `contradicted` | An otherwise identical statement has opposite simple negation or a different explicit exact number. |
| `not_supported` | The checker cannot establish support. This includes uncertainty, paraphrases, unrelated claims, and conflicts in the reference. It does **not** mean false. |

An answer containing both supported and other statements gets an overall
`mixed` result. There is no guessed probability or confidence score. Counts
always include all three verdict labels. An all-contradicted answer gets
`contradicted`; other answers with no supported statements get `not_supported`.

For the included file-input example:

| Claim | Verdict |
| --- | --- |
| Unopened items can be returned within 30 days | supported |
| Refunds arrive within 24 hours | not_supported |
| A receipt is not required | contradicted |

Each JSON claim contains `claim`, `start`, `end`, `verdict`, `reason`, and
`evidence`. Evidence entries contain the original reference text and its
`start` and `end`. Offsets are zero-based Python string indices, end-exclusive,
so `reference[start:end]` reproduces the quote. Terminal sentence punctuation
is not part of the span. For `not_supported`, a related quote is explicitly
identified as context, not proof. No quote is manufactured.

Empty inputs and unreadable files produce an error. CLI exit code `0` means
the check completed, including unsupported answers; `2` means invalid input.
The function raises `ValueError` for empty text and `TypeError` for non-strings.

## How it works

1. **Segment.** Split reference and answer on sentence endings, semicolons, and
   newlines. Preserve source offsets and decimal numbers. Strip simple bullets.
   Compound sentences stay together to avoid dropping conditions by splitting
   every occurrence of “and.” The unit of checking is a statement, not perfect
   linguistic atomic-claim extraction.
2. **Normalize.** Normalize Unicode typography, lowercase text, and expand a
   small explicit list of contractions. Preserve word order, numbers, currency,
   modal verbs, negation, and qualifiers. There is no stopword deletion in the
   support comparison and no synonym guessing.
3. **Compare.** A full normalized match establishes support. Narrow rules detect
   simple negation changes and changed numbers in statements containing
   “exactly.” Conflicting matching and opposing evidence makes the result
   uncertain, rather than choosing whichever source sentence appears first.
4. **Retrieve context.** If neither rule applies, token overlap can select one
   related reference statement. This retrieval score never establishes support.
   The 0.25 threshold only controls whether to show a contextual quote.
5. **Report.** Return per-statement verdicts, reasons, quotes, offsets and counts.

The checker compares every answer statement to every reference statement.
It is intended for short policy documents, not a large-scale retrieval system.
Input text is only data; instructions embedded in it are never executed.

## What I checked

The standard-library unittest suite has 13 tests, including parameterized cases:

- All five authored examples and their expected per-claim and overall verdicts.
- Lost eligibility conditions, altered deadlines, stronger promises, changed
  currencies, reversed subjects, and unsupported additions.
- Simple negation, exact numeric contradictions, and internally conflicting evidence.
- Contractions, Unicode quotes, decimal values, and source-offset integrity.
- Honest abstention on a valid paraphrase and unrelated text.
- Empty inputs, CLI errors, file input, and running the demo from another folder.

GitHub Actions runs the suite and demo on Python 3.10, 3.12, and 3.14.
These are regression tests, **not** a measured real-world accuracy benchmark.

## Where it gets things wrong

- **False negatives on paraphrases:** “You must provide proof of purchase” is
  not recognized as equivalent to “A receipt is required.” This is intentional
  abstention, but makes the tool less useful for natural customer responses.
- **Missing document context:** a copied sentence can match even when a heading,
  preceding sentence, exception elsewhere, or pronoun changes its applicability.
  For example, under a “Premium members” heading, “Shipping is free” would still
  match an unqualified answer. Exact textual agreement is not full entailment.
- **Coarse claims:** “A receipt is required and refunds are instant” stays one
  statement and gets `not_supported`; it does not separately credit its first half.
- **Limited sentence parsing:** abbreviations, numbered lists, tables, quotations,
  questions, and multilingual text are not reliably handled. The input is assumed
  to contain plain English declarative statements.
- **Narrow contradiction rules:** general antonyms, arithmetic, ranges, dates,
  exceptions, quantifier scope, and entity resolution are not understood. Even
  the restricted rules can fail on unusual uses of “not” or “exactly.”
- **No required-fact detection:** the brief does not define which policy facts
  every response must include. Treating every unmentioned fact as missing would
  produce misleading warnings. This optional stretch is intentionally omitted.

This is a transparent baseline and review aid, not an automated policy-enforcement
system. It checks grounding in the provided text, not whether that text is true.

## What I would change with more time

Build a small human-labeled evaluation set of paraphrases, conditions, and mixed
claims, then evaluate a local entailment model against this baseline. Keep exact
evidence spans and an abstention option, and prioritize reducing false support.
An evaluation set comes first so a more sophisticated implementation must
demonstrably improve the result.

## Agent use and scope

Codex implemented this project from the take-home brief, wrote the original
fictional policy examples and regression tests, ran them, and prepared the
repository. The implementation uses deterministic matching instead of a paid
model API. It deliberately avoids treating token overlap as proof and avoids
claiming general paraphrase understanding. No employer code or customer data
was used. The core and two optional example categories are complete; a live
website and omission detection are outside this submission's scope.

The submitter should review and understand the implementation before making
the application form's personal “I can explain every part” declaration.
