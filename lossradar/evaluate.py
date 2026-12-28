"""evaluate.py -- score the classifier's predictions against the human labels.

    labels.csv  (human: column `label`)
        vs
    predictions.csv  (classifier: column `predicted_label`)
    matched on `id`

labels.csv is used ONLY here, for evaluation. It is never an input to the classifier.

Positive class = YES (an insurable loss event).

Usage:
    python evaluate.py
    python evaluate.py --labels labels.csv --predictions predictions.csv

Outputs:
    - a full evaluation report to the terminal
    - disagreements.csv  (id, snippets, human_label, predicted_label, confidence, method, reason)
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

DEFAULT_LABELS = "labels.csv"
DEFAULT_PREDICTIONS = "predictions.csv"
DISAGREEMENTS_FILE = "disagreements.csv"

VALID_LABELS = ("YES", "NO")
POSITIVE = "YES"

DISAGREEMENT_COLUMNS = [
    "id", "snippets", "human_label", "predicted_label", "confidence", "method", "reason",
]


class EvaluationError(Exception):
    """Raised for any data problem that would make the evaluation invalid."""


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #

@dataclass
class Record:
    id: str
    snippet: str
    human_label: str
    predicted_label: str
    confidence: str
    method: str
    reason: str


def _norm_snippet(text: str) -> str:
    """Ignore surrounding whitespace and stray quotes when comparing snippet text."""
    return text.strip().rstrip('"').strip()


def load_labels(path: Path) -> dict[str, dict[str, str]]:
    """Read labels.csv -> {id: {"snippet", "label"}}.

    The file's expected schema is id,snippets,label,confidence,justification. Two rows
    have malformed quoting that spills the snippet across extra CSV fields; because the
    final three logical columns (label, confidence, justification) are always well formed,
    we can still recover every row: label is the 3rd-from-last field and the snippet is
    everything between the id and the label.
    """
    if not path.is_file():
        raise EvaluationError(f"Labels file not found: {path}")

    rows: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            raise EvaluationError(f"{path} is empty.")
        if header[:3] != ["id", "snippets", "label"]:
            raise EvaluationError(
                f"{path} header must start with id,snippets,label -- found: {header}"
            )

        for line_no, fields in enumerate(reader, start=2):
            if not fields or all(c.strip() == "" for c in fields):
                continue
            if len(fields) < 5:
                raise EvaluationError(
                    f"{path} line {line_no}: expected at least 5 columns, got {len(fields)}: {fields}"
                )
            snippet_id = fields[0].strip()
            label = fields[-3].strip().upper()
            snippet = ",".join(fields[1:-3]) if len(fields) > 5 else fields[1]
            if snippet_id in rows:
                raise EvaluationError(f"{path}: duplicate id {snippet_id!r}")
            rows[snippet_id] = {"snippet": _norm_snippet(snippet), "label": label}
    if not rows:
        raise EvaluationError(f"{path} has no data rows.")
    return rows


def load_predictions(path: Path) -> dict[str, dict[str, str]]:
    """Read predictions.csv -> {id: {snippet, predicted_label, confidence, method, reason}}."""
    if not path.is_file():
        raise EvaluationError(f"Predictions file not found: {path}")

    required = {"id", "snippets", "predicted_label", "confidence", "method", "reason"}
    rows: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise EvaluationError(
                f"{path} is missing column(s): {', '.join(sorted(missing))}"
            )
        for line_no, row in enumerate(reader, start=2):
            snippet_id = (row["id"] or "").strip()
            if not snippet_id:
                raise EvaluationError(f"{path} line {line_no}: empty id")
            if snippet_id in rows:
                raise EvaluationError(f"{path}: duplicate id {snippet_id!r}")
            rows[snippet_id] = {
                "snippet": _norm_snippet(row["snippets"] or ""),
                "predicted_label": (row["predicted_label"] or "").strip().upper(),
                "confidence": (row["confidence"] or "").strip().upper(),
                "method": (row["method"] or "").strip().upper(),
                "reason": (row["reason"] or "").strip(),
            }
    if not rows:
        raise EvaluationError(f"{path} has no data rows.")
    return rows


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #

def validate_and_merge(
    labels: dict[str, dict[str, str]], predictions: dict[str, dict[str, str]]
) -> list[Record]:
    """Cross-check the two datasets and return one merged Record per id (sorted by id)."""
    label_ids, pred_ids = set(labels), set(predictions)

    if label_ids != pred_ids:
        only_labels = sorted(label_ids - pred_ids, key=_id_sort_key)
        only_preds = sorted(pred_ids - label_ids, key=_id_sort_key)
        raise EvaluationError(
            "ID mismatch between labels.csv and predictions.csv.\n"
            f"  only in labels.csv:      {only_labels or '(none)'}\n"
            f"  only in predictions.csv: {only_preds or '(none)'}"
        )

    if len(labels) != len(predictions):
        raise EvaluationError(
            f"Record count mismatch: labels.csv has {len(labels)}, predictions.csv has {len(predictions)}."
        )

    bad_human = sorted(
        (i for i, v in labels.items() if v["label"] not in VALID_LABELS), key=_id_sort_key
    )
    if bad_human:
        raise EvaluationError(
            f"labels.csv has labels outside {VALID_LABELS} for ids: {bad_human}"
        )
    bad_pred = sorted(
        (i for i, v in predictions.items() if v["predicted_label"] not in VALID_LABELS),
        key=_id_sort_key,
    )
    if bad_pred:
        raise EvaluationError(
            f"predictions.csv has predicted_label outside {VALID_LABELS} for ids: {bad_pred}"
        )

    snippet_mismatch = sorted(
        (i for i in labels if labels[i]["snippet"] != predictions[i]["snippet"]),
        key=_id_sort_key,
    )
    if snippet_mismatch:
        lines = "\n".join(
            f"  id {i}:\n    labels.csv:      {labels[i]['snippet']!r}\n"
            f"    predictions.csv: {predictions[i]['snippet']!r}"
            for i in snippet_mismatch
        )
        raise EvaluationError(
            "Snippet text does not match between labels.csv and predictions.csv "
            f"for {len(snippet_mismatch)} id(s):\n{lines}"
        )

    records = []
    for snippet_id in sorted(labels, key=_id_sort_key):
        pred = predictions[snippet_id]
        records.append(
            Record(
                id=snippet_id,
                snippet=pred["snippet"],
                human_label=labels[snippet_id]["label"],
                predicted_label=pred["predicted_label"],
                confidence=pred["confidence"],
                method=pred["method"],
                reason=pred["reason"],
            )
        )
    return records


def _id_sort_key(value: str):
    """Sort ids numerically when possible, else lexicographically."""
    try:
        return (0, int(value))
    except (TypeError, ValueError):
        return (1, str(value))


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #

@dataclass
class Metrics:
    n: int
    tp: int
    tn: int
    fp: int
    fn: int

    @property
    def accuracy(self) -> Optional[float]:
        return _safe_div(self.tp + self.tn, self.n)

    @property
    def precision(self) -> Optional[float]:
        return _safe_div(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> Optional[float]:
        return _safe_div(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> Optional[float]:
        p, r = self.precision, self.recall
        if p is None or r is None or (p + r) == 0:
            return None
        return 2 * p * r / (p + r)


def _safe_div(numerator: float, denominator: float) -> Optional[float]:
    return numerator / denominator if denominator else None


def compute_metrics(records: list[Record]) -> Metrics:
    """Confusion counts with YES as the positive class."""
    tp = tn = fp = fn = 0
    for r in records:
        actual_yes = r.human_label == POSITIVE
        pred_yes = r.predicted_label == POSITIVE
        if pred_yes and actual_yes:
            tp += 1
        elif pred_yes and not actual_yes:
            fp += 1
        elif not pred_yes and actual_yes:
            fn += 1
        else:
            tn += 1
    return Metrics(n=len(records), tp=tp, tn=tn, fp=fp, fn=fn)


# --------------------------------------------------------------------------- #
# Error-analysis hints (neutral -- never picks a winner)
# --------------------------------------------------------------------------- #

def disagreement_hint(record: Record) -> str:
    """A short, neutral note on *why* the two might differ. No verdict on who is right."""
    direction = (
        "classifier flagged YES where the human said NO (possible false alarm)"
        if record.predicted_label == POSITIVE
        else "classifier said NO where the human said YES (possible miss)"
    )
    if record.method == "FALLBACK":
        basis = (
            "The rule layer could not resolve this snippet and the run was offline, so the "
            "RUBRIC.md tie-break (default YES / LOW, favour recall) was applied instead of an "
            "LLM judgement. A real LLM call may land differently."
        )
    elif record.method == "LLM":
        basis = (
            "The LLM made this call from the rubric text alone; the disagreement is a "
            "genuine interpretation gap between the LLM's reading and the human's."
        )
    else:  # RULE
        basis = (
            "A deterministic rule fired on surface wording. Check whether the rule's "
            "keyword trigger matched the true meaning of the snippet, and whether the "
            "human label follows RUBRIC.md or departs from it."
        )
    return f"{direction}. {basis} Classifier's stated reason: \"{record.reason}\""


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #

def _fmt(value: Optional[float]) -> str:
    return f"{value:.3f}" if value is not None else "n/a"


def _fmt_pct(value: Optional[float]) -> str:
    return f"{value * 100:.1f}%" if value is not None else "n/a"


def print_report(records: list[Record], disagreements: list[Record]) -> None:
    overall = compute_metrics(records)

    print("=" * 50)
    print("CLASSIFIER EVALUATION")
    print("=" * 50)
    print()
    print(f"Total examples: {overall.n}")
    print(f"Human YES: {sum(1 for r in records if r.human_label == POSITIVE)}   "
          f"Human NO: {sum(1 for r in records if r.human_label == 'NO')}")
    print()
    print("Positive class = YES (an insurable loss event).")
    print()
    print("Confusion Matrix:")
    print("                 Actual YES    Actual NO")
    print(f"Predicted YES    {overall.tp:>9}    {overall.fp:>9}")
    print(f"Predicted NO     {overall.fn:>9}    {overall.tn:>9}")
    print()
    print(f"  TP = {overall.tp:>2}  classifier YES & human YES  -> loss event correctly flagged")
    print(f"  TN = {overall.tn:>2}  classifier NO  & human NO   -> non-event correctly ignored")
    print(f"  FP = {overall.fp:>2}  classifier YES & human NO   -> false alarm, analyst reviews a non-event")
    print(f"  FN = {overall.fn:>2}  classifier NO  & human YES  -> missed loss event, not surfaced")
    print()
    print("Metrics (formula -> value):")
    print(f"  Accuracy  = (TP+TN) / total              = ({overall.tp}+{overall.tn}) / {overall.n}"
          f"           = {_fmt(overall.accuracy)}")
    print(f"  Precision = TP / (TP+FP)                 = {overall.tp} / ({overall.tp}+{overall.fp})"
          f"{'':>{max(0, 13 - len(str(overall.tp)) - len(str(overall.fp)))}}= {_fmt(overall.precision)}")
    print(f"  Recall    = TP / (TP+FN)                 = {overall.tp} / ({overall.tp}+{overall.fn})"
          f"{'':>{max(0, 13 - len(str(overall.tp)) - len(str(overall.fn)))}}= {_fmt(overall.recall)}")
    print(f"  F1        = 2*P*R / (P+R)                = harmonic mean of precision & recall"
          f"  = {_fmt(overall.f1)}")
    print()
    print("  Precision: of everything flagged YES, the share that really is a loss event")
    print("             (low precision = many false alarms).")
    print("  Recall:    of all real loss events, the share the classifier caught")
    print("             (low recall = misses; RUBRIC.md favours recall, so FN is the costlier error).")
    print()

    print("-" * 50)
    print("METHOD BREAKDOWN")
    print("-" * 50)
    total = len(records)
    for method in ("RULE", "LLM", "FALLBACK"):
        subset = [r for r in records if r.method == method]
        share = _fmt_pct(_safe_div(len(subset), total))
        print()
        print(f"{method}: {len(subset)} / {total}  ({share})")
        if not subset:
            print("   (no predictions with this method in this run -- metrics not applicable)")
            continue
        m = compute_metrics(subset)
        print(f"   confusion: TP={m.tp} TN={m.tn} FP={m.fp} FN={m.fn}")
        print(f"   accuracy = {_fmt(m.accuracy)}")
        # Precision/recall are only meaningful when the relevant denominator is non-zero.
        if (m.tp + m.fp) > 0:
            print(f"   precision = {_fmt(m.precision)}")
        else:
            print("   precision = n/a (no YES predictions in this subgroup)")
        if (m.tp + m.fn) > 0:
            print(f"   recall    = {_fmt(m.recall)}")
        else:
            print("   recall    = n/a (no actual YES in this subgroup)")
        print(f"   f1        = {_fmt(m.f1)}")
        if method == "FALLBACK":
            preds = {r.predicted_label for r in subset}
            if preds == {POSITIVE}:
                print("   note: every FALLBACK prediction is YES by design (rubric tie-break),")
                print("         so these subgroup numbers mostly measure how often the deferred")
                print("         cases turned out to be real loss events.")

    print()
    print("-" * 50)
    print("DISAGREEMENTS")
    print("-" * 50)
    print()
    print(f"{len(disagreements)} of {total} predictions differ from the human label.")
    if not disagreements:
        print("(none)")
    for r in disagreements:
        print()
        print(f"ID:         {r.id}")
        print(f"Snippet:    {r.snippet}")
        print(f"Human:      {r.human_label}")
        print(f"Classifier: {r.predicted_label}")
        print(f"Method:     {r.method}")
        print(f"Confidence: {r.confidence}")
        print(f"Reason:     {r.reason}")
        print(f"  [1] Raw disagreement:        human={r.human_label}  classifier={r.predicted_label}")
        print(f"  [2] Possible reason:         {disagreement_hint(r)}")

    print()
    print("-" * 50)
    print("END")
    print("=" * 50)


def save_disagreements(disagreements: list[Record], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(DISAGREEMENT_COLUMNS)
        for r in disagreements:
            writer.writerow(
                [r.id, r.snippet, r.human_label, r.predicted_label, r.confidence, r.method, r.reason]
            )


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--labels", default=DEFAULT_LABELS, help=f"human labels CSV (default: {DEFAULT_LABELS})")
    parser.add_argument(
        "--predictions", default=DEFAULT_PREDICTIONS,
        help=f"classifier predictions CSV (default: {DEFAULT_PREDICTIONS})",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    try:
        labels = load_labels(Path(args.labels))
        predictions = load_predictions(Path(args.predictions))
        records = validate_and_merge(labels, predictions)

        disagreements = [r for r in records if r.human_label != r.predicted_label]
        disagreements.sort(key=lambda r: _id_sort_key(r.id))

        print_report(records, disagreements)
        save_disagreements(disagreements, Path(DISAGREEMENTS_FILE))
        print(f"\nWrote {len(disagreements)} disagreement row(s) to {DISAGREEMENTS_FILE}")
        return 0
    except EvaluationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
