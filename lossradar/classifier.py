"""classifier.py -- Hybrid (rules + LLM) classifier for insurable-loss-event detection.

Pipeline:

    snippets.csv
        |
        v
    Stage 1: deterministic rule layer  --> clear YES / clear NO
        |
        v (only the cases the rules cannot resolve)
    Stage 2: LLM layer                  --> YES / NO
        |
        v
    predictions.csv

RUBRIC.md is the single source of truth for the classification policy. The rule layer
encodes only the parts of the rubric that can be decided deterministically and with high
precision; everything else is deferred to the LLM. With --offline (no API key), the
unresolved cases fall back to the rubric's own tie-break (step 6: favour recall) and are
clearly marked method=FALLBACK so evaluation can see exactly which predictions are provisional.

labels.csv is NEVER read here. Evaluation is a separate step (evaluate.py).

Usage:
    python classifier.py
    python classifier.py --input snippets.csv --output predictions.csv
    python classifier.py --offline          # rule layer only, no LLM calls

LLM configuration (environment variables, or a .env file):
    GEMINI_API_KEY   required for the LLM fallback (not needed with --offline)
    MODEL_NAME       optional Gemini model override (default: gemini-2.5-flash)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

# Load configuration from a .env file in the project root (GEMINI_API_KEY, MODEL_NAME).
# The .env file is git-ignored; .env.example documents the expected keys.
# Existing real environment variables are NOT overridden.
load_dotenv(Path(__file__).with_name(".env"))


# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

DEFAULT_INPUT = "snippets.csv"
DEFAULT_OUTPUT = "predictions.csv"
DEFAULT_RUBRIC = "RUBRIC.md"
OUTPUT_COLUMNS = ["id", "snippets", "predicted_label", "confidence", "method", "reason"]

VALID_LABELS = ("YES", "NO")
VALID_CONFIDENCE = ("HIGH", "LOW")


class ClassifierError(Exception):
    """User-facing error: bad input, missing configuration, or unrecoverable LLM failure."""


class LLMResponseError(Exception):
    """The LLM replied but the response could not be parsed into a valid label."""


# --------------------------------------------------------------------------- #
# Stage 1 -- rule layer vocabulary (all derived from RUBRIC.md)
# --------------------------------------------------------------------------- #

# Named perils from RUBRIC.md "YES" criterion 2. Word-boundary matched.
PERIL_TERMS = [
    r"\bfire\b", r"\bfires\b", r"\bblaze\b", r"\bwildfire\b", r"\bwildfires\b",
    r"\bflood\b", r"\bfloods\b", r"\bflooding\b", r"\bfloodwaters?\b",
    r"\bstorm\b", r"\bstorms\b", r"\bhurricane\b", r"\bcyclone\b", r"\btyphoon\b", r"\btornado\b",
    r"\bhail\b", r"\bhailstorm\b", r"\bhailstorms\b",
    r"\bearthquake\b", r"\bquake\b",
    r"\bexplosion\b", r"\bblast\b",
    r"\bcollapse\b", r"\bcollapsed\b",
    r"\blandslide\b", r"\bmudslide\b",
    r"\bscaffolding failure\b", r"\bstructural failure\b",
]

# Transport / marine casualties that ARE the insured loss even before a damage tally
# (RUBRIC.md YES criterion 3: "ship grounding ... inherently generates claims").
INHERENT_CASUALTY_TERMS = [
    r"\baground\b", r"run aground", r"ran aground", r"\bgrounding\b",
    r"\bderailed\b", r"\bderailment\b",
    r"\bcapsized\b", r"\bsank\b", r"\bsinking\b",
    r"\bcollision\b", r"\bcollided\b",
]

# Positive evidence that a loss has occurred (RUBRIC.md YES criterion 3).
DAMAGE_TERMS = [
    r"\bdestroyed\b", r"\bdamaged\b", r"\bdamage\b", r"\blevelled\b", r"\bleveled\b",
    r"\brazed\b", r"\bflattened\b", r"\bsubmerged\b", r"\bengulfed\b", r"\bgutted\b",
    r"\bburning\b", r"\bablaze\b", r"\bon fire\b",
    r"\binjured\b", r"\binjuries\b", r"\bhospitalised\b", r"\bhospitalized\b",
    r"\bcasualties\b", r"\bkilled\b", r"\bdead\b", r"\bdeaths\b", r"\bfatalities\b",
    r"\bmissing\b", r"\btrapped\b", r"\brubble\b",
    r"without power", r"offline for", r"brought down", r"knocked out",
]

# Cyber attack + real operational impact => YES (RUBRIC.md edge case "Cyber").
CYBER_ATTACK_TERMS = [r"\bransomware\b", r"cyber-?attack", r"cyber incident", r"\bmalware\b", r"hacking group"]
CYBER_IMPACT_TERMS = [
    r"halted", r"halt(?:ed|s)? production", r"suspended (?:production|operations)",
    r"disrupted", r"\boffline\b", r"paralysed", r"paralyzed", r"crippled",
    r"down for (?:days|weeks|hours)", r"unable to operate", r"forced .* to (?:stop|shut)",
]

# Markers that keep a YES at LOW confidence (RUBRIC.md "Confidence" -> LOW).
UNVERIFIED_TERMS = [
    r"preliminary", r"unverified", r"unconfirmed", r"not yet confirmed",
    r"local media", r"local sources", r"single eyewitness", r"reports suggest",
    r"reportedly", r"\balleged\b", r"\bso far\b", r"details (?:are|remain)",
]

# Explicit "nothing happened" statements -- neutralise nearby damage words and
# unlock the precautionary NO rule (RUBRIC.md decision-rule step 4).
NO_LOSS_PHRASES = [
    r"no injuries", r"no casualties", r"no fatalities", r"no oil spill", r"no leak",
    r"no damage", r"no misuse", r"no harm", r"no incidents", r"without incident",
    r"has not confirmed", r"have not confirmed", r"not been confirmed",
    r"no evidence of", r"landed safely",
]

NEGATION_CUES = ("no ", "not ", "n't ", "without ", "denies ", "denied ")

# --- NO categories (RUBRIC.md "NO" list). Each: name, terms, confidence, needs_no_loss ---

MARKET_TERMS = [
    r"shares? in", r"share price", r"\bstock (?:market|price|exchange)\b", r"\bstocks (?:fell|rose)\b", r"fell \d", r"rose \d",
    r"down \d+%", r"up \d+%", r"\banalysts?\b", r"downgraded", r"upgraded its (?:rating|outlook)",
    r"series [a-e] funding", r"raised \$", r"funding round", r"\bvaluation\b",
    r"premiums? (?:will|to|are expected to) rise", r"insurance premiums?",
    r"reinsurance (?:cover|rates?|pricing|prices?)", r"\brenewals?\b", r"brokers said",
    r"price of reinsurance", r"filed for administration", r"bankruptcy", r"insolvency",
    r"chapter 11", r"stop underwriting", r"capital (?:withdrawal|flight)",
]
RESEARCH_TERMS = [
    r"a new study", r"\bstudy (?:finds|shows|suggests|warns)", r"researchers? (?:find|found|say)",
    r"academic paper", r"paper proposes", r"peer-reviewed", r"\bjournal\b",
    r"new (?:method|model|technique|approach) for", r"machine-learning method",
]
FORECAST_TERMS = [
    r"\bforecast\b", r"\bforecasts?\b", r"forecast to", r"expected to strengthen",
    r"is likely to", r"are forecast", r"seasonal outlook", r"\boutlook\b",
    r"predict(?:ing|s|ed)", r"projection", r"red-?flag", r"warnings? for",
    r"could (?:strengthen|intensify|hit|bring|develop)", r"may (?:strengthen|develop|form)",
    r"strike ballot", r"\bballot\b", r"threat of", r"braces for", r"on alert for",
]
LITIGATION_TERMS = [
    r"court ordered", r"court ruled", r"judge ordered", r"ordered .* to pay",
    r"damages over", r"over historical", r"\blawsuit\b", r"jury (?:found|awarded)",
]
POLICY_TERMS = [
    r"announced a consultation", r"\bconsultation\b", r"\bregulations?\b", r"\bregulatory\b",
    r"government announced", r"announced (?:new )?(?:regulations|guidelines|requirements|rules|a review|a policy|it would)",
    r"sustainability requirements", r"sporting body", r"host cities", r"bidding for",
]
ROUTINE_TERMS = [
    r"described (?:it )?as routine", r"\broutine\b",
    r"software (?:fault|glitch|bug|upgrade|update|issue)", r"booking system", r"\bit system\b",
    r"crane software", r"upgrade that overran", r"planned (?:outage|maintenance)",
    r"no incidents were reported", r"reopened by morning",
]
DATA_EXPOSURE_TERMS = [r"misconfigur", r"briefly exposed", r"exposed customer", r"data (?:was )?exposed"]
PRECAUTION_TERMS = [r"as a precaution", r"precautionary", r"shut down as a precaution"]

NO_CATEGORIES = [
    ("market or financial news", MARKET_TERMS, "HIGH", False),
    ("research or methodology", RESEARCH_TERMS, "HIGH", False),
    ("forecast, warning or threatened action", FORECAST_TERMS, "HIGH", False),
    ("litigation over a historical event", LITIGATION_TERMS, "HIGH", False),
    ("regulation, policy or sport", POLICY_TERMS, "HIGH", False),
    ("routine or non-physical disruption", ROUTINE_TERMS, "HIGH", False),
    ("data exposure with no reported harm", DATA_EXPOSURE_TERMS, "LOW", True),
    ("precautionary action with no confirmed damage", PRECAUTION_TERMS, "LOW", True),
]


# --------------------------------------------------------------------------- #
# Small regex helpers
# --------------------------------------------------------------------------- #

def find_any(text: str, patterns: list[str]) -> list[str]:
    """Return the matched substrings for every pattern that occurs in `text`."""
    hits: list[str] = []
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            hits.append(m.group(0))
    return hits


def find_unnegated(text: str, patterns: list[str]) -> list[str]:
    """Like `find_any`, but drop matches immediately preceded by a negation cue.

    Guards against "has not confirmed casualties" / "no oil spill" being read as
    positive loss evidence.
    """
    hits: list[str] = []
    for pat in patterns:
        for m in re.finditer(pat, text):
            window = text[max(0, m.start() - 22): m.start()]
            if not any(cue in window for cue in NEGATION_CUES):
                hits.append(m.group(0))
    return hits


# --------------------------------------------------------------------------- #
# Stage 1 -- deterministic rule classifier
# --------------------------------------------------------------------------- #

def classify_with_rules(snippet: str) -> tuple[Optional[str], str, str]:
    """Apply the high-precision rule layer.

    Returns (label, confidence, reason) where label is "YES", "NO", or None.
    None means "the rules are not confident" -> the caller sends it to the LLM.
    The layer deliberately favours precision: when in doubt it returns None.
    """
    text = snippet.lower().strip()
    if not text:
        return "NO", "LOW", "Empty snippet; nothing to classify."

    low_conf = bool(find_any(text, UNVERIFIED_TERMS))
    perils = find_any(text, PERIL_TERMS)
    damage = find_unnegated(text, DAMAGE_TERMS)

    # 1. Cyber attack with confirmed operational impact -> YES (rubric edge case "Cyber").
    cyber = find_any(text, CYBER_ATTACK_TERMS)
    if cyber and find_any(text, CYBER_IMPACT_TERMS):
        conf = "LOW" if low_conf else "HIGH"
        return "YES", conf, f"Cyber attack ('{cyber[0]}') with confirmed operational disruption -- rubric: cyber counts when operations are halted."

    # 2. Named peril + positive, un-negated loss evidence -> YES (rubric YES criteria 1-3).
    if perils and damage:
        conf = "LOW" if low_conf else "HIGH"
        return "YES", conf, f"Confirmed peril ('{perils[0]}') with reported loss ('{damage[0]}') -- meets rubric YES criteria 1-3."

    # 3. Transport / marine casualty that is itself the loss -> YES (rubric YES criterion 3).
    casualty = find_any(text, INHERENT_CASUALTY_TERMS)
    if casualty and not find_any(text, FORECAST_TERMS):
        conf = "HIGH" if damage and not low_conf else "LOW"
        return "YES", conf, f"Transport/marine casualty ('{casualty[0]}') -- inherently claims-generating per rubric YES criterion 3."

    # 4. NO categories from the rubric's NO list (never overriding a real physical-loss signal).
    for name, terms, conf, needs_no_loss in NO_CATEGORIES:
        hit = find_any(text, terms)
        if not hit:
            continue
        if needs_no_loss and not find_any(text, NO_LOSS_PHRASES):
            continue
        if perils and damage:  # defensive: a genuine loss event always wins
            break
        return "NO", conf, f"Excluded by rubric NO list -- {name} (matched '{hit[0]}')."

    # 5. Rules not confident -> LLM.
    return None, "LOW", "No high-precision rule matched; deferring to the LLM."


# --------------------------------------------------------------------------- #
# Stage 2 -- LLM classifier
# --------------------------------------------------------------------------- #

def build_llm_prompt(rubric_text: str, snippet: str) -> str:
    """Construct the LLM prompt: full rubric + snippet + strict output contract.

    The human labels (labels.csv) are never included -- the LLM must decide independently.
    """
    return f"""You classify news snippets for an insurance news-monitoring system.

Apply the rubric below EXACTLY. It is the only policy that matters.

<rubric>
{rubric_text}
</rubric>

Classify this single snippet:
<snippet>
{snippet}
</snippet>

Decision guidance (all from the rubric):
- "YES" = the snippet describes an insurable loss event as defined by the rubric.
- "NO"  = it does not.
- A forecast, warning, outlook or threatened action is NOT an event.
- Market, financial, insurance-industry, research, regulation, litigation-over-past-events,
  opinion and sport news are NOT loss events, even when they mention a peril or an insurer.
- Distinguish a confirmed physical incident from a warning or a prediction.
- Potential loss with no confirmed damage: follow the rubric's edge-case and confidence rules.
- Preliminary / unverified / single-source reports: classify on the event described,
  usually at LOW confidence -- do not downgrade to NO just for being early.
- Precautionary shutdowns or evacuations with no confirmed damage and no loss-causing event: NO.
- Do not rely on any outside knowledge of how a human labelled this item.

Respond with ONLY a JSON object, no markdown fences and no extra text:
{{"label": "YES" or "NO", "confidence": "HIGH" or "LOW", "reason": "one short sentence"}}"""


def parse_llm_json(raw: str) -> dict:
    """Parse and validate the model's JSON reply. Raises LLMResponseError on bad output."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise LLMResponseError(f"No JSON object found in LLM output: {raw!r}")
        try:
            obj = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMResponseError(f"Malformed JSON in LLM output: {raw!r}") from exc

    if not isinstance(obj, dict):
        raise LLMResponseError(f"LLM output is not a JSON object: {raw!r}")

    label = str(obj.get("label", "")).strip().upper()
    confidence = str(obj.get("confidence", "")).strip().upper()
    reason = str(obj.get("reason", "")).strip() or "(no reason given)"

    if label not in VALID_LABELS:
        raise LLMResponseError(f"Invalid label from LLM: {label!r}")
    if confidence not in VALID_CONFIDENCE:
        confidence = "LOW"  # be cautious rather than fail the whole run

    return {"label": label, "confidence": confidence, "reason": reason}


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ClassifierError(
            f"Environment variable {name} is not set. Set it (or add it to a .env file), "
            f"or run with --offline."
        )
    return value


def _call_gemini(prompt: str, timeout: int) -> str:
    """One call to the Google Gemini REST API. Returns the raw text part.

    The API key is passed in the ``x-goog-api-key`` header (never in the URL or query
    string) so it cannot leak into error messages, logs, or tracebacks.
    """
    api_key = _require_env("GEMINI_API_KEY")
    model = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    resp = requests.post(
        url, headers={"x-goog-api-key": api_key}, json=payload, timeout=timeout
    )
    resp.raise_for_status()
    data = resp.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        raise LLMResponseError(f"Unexpected Gemini response shape: {data}") from exc


def classify_with_llm(snippet: str, rubric_text: str, *, timeout: int = 30, attempts: int = 2) -> dict:
    """Send an ambiguous snippet to Gemini. Retries once with a stricter nudge.

    Raises ClassifierError if every attempt fails.
    """
    prompt = build_llm_prompt(rubric_text, snippet)
    last_error: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return parse_llm_json(_call_gemini(prompt, timeout))
        except (requests.RequestException, LLMResponseError) as exc:
            last_error = exc
            if attempt < attempts:
                time.sleep(1.5 * attempt)
                prompt += "\n\nYour previous reply could not be parsed. Return ONLY the JSON object."

    raise ClassifierError(
        f"LLM classification failed after {attempts} attempt(s) for snippet "
        f"{snippet[:60]!r}...: {last_error}"
    )


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #

@dataclass
class Prediction:
    id: str
    snippets: str
    predicted_label: str
    confidence: str
    method: str  # RULE | LLM | FALLBACK
    reason: str


def load_rubric(path: Path) -> str:
    if not path.is_file():
        raise ClassifierError(f"Rubric file not found: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ClassifierError(f"Rubric file is empty: {path}")
    return text


def load_snippets(path: Path) -> list[dict]:
    """Read snippets.csv and validate its shape. The file is opened read-only."""
    if not path.is_file():
        raise ClassifierError(f"Input file not found: {path}")
    try:
        with path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            fieldnames = reader.fieldnames or []
            missing = {"id", "snippets"} - set(fieldnames)
            if missing:
                raise ClassifierError(
                    f"{path} is missing required column(s): {', '.join(sorted(missing))}. "
                    f"Found: {', '.join(fieldnames) or '(none)'}"
                )
            rows = [dict(row) for row in reader]
    except csv.Error as exc:
        raise ClassifierError(f"Malformed CSV in {path}: {exc}") from exc

    if not rows:
        raise ClassifierError(f"No data rows in {path}.")

    seen: set[str] = set()
    for row in rows:
        snippet_id = (row.get("id") or "").strip()
        if not snippet_id:
            raise ClassifierError(f"Row with empty id: {row}")
        if snippet_id in seen:
            raise ClassifierError(f"Duplicate id in {path}: {snippet_id}")
        seen.add(snippet_id)
    return rows


def build_prediction(
    row: dict, rubric_text: str, *, offline: bool, stats: dict
) -> Prediction:
    """Route one snippet through the hybrid pipeline and return a Prediction."""
    snippet = row["snippets"]
    label, confidence, reason = classify_with_rules(snippet)

    if label is not None:
        stats["RULE"] += 1
        return Prediction(row["id"], snippet, label, confidence, "RULE", reason)

    if offline:
        stats["FALLBACK"] += 1
        return Prediction(
            row["id"], snippet, "YES", "LOW", "FALLBACK",
            "Rules could not decide and no LLM was used; flagged for human review.",
        )

    try:
        result = classify_with_llm(snippet, rubric_text)
    except ClassifierError as exc:
        # One failed API call must not stop the feed: keep the item and send it to a person.
        print(f"WARNING: {exc}", file=sys.stderr)
        stats["FALLBACK"] += 1
        return Prediction(
            row["id"], snippet, "YES", "LOW", "FALLBACK",
            "The LLM call failed; flagged for human review.",
        )
    stats["LLM"] += 1
    return Prediction(
        row["id"], snippet, result["label"], result["confidence"], "LLM", result["reason"]
    )


def save_predictions(predictions: list[Prediction], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(OUTPUT_COLUMNS)
        for p in predictions:
            writer.writerow(
                [p.id, p.snippets, p.predicted_label, p.confidence, p.method, p.reason]
            )


def print_summary(predictions: list[Prediction], stats: dict) -> None:
    yes = sum(1 for p in predictions if p.predicted_label == "YES")
    no = sum(1 for p in predictions if p.predicted_label == "NO")
    print("\n--- summary ---")
    print(f"Total snippets:        {len(predictions)}")
    print(f"Rule classifications:  {stats['RULE']}")
    print(f"LLM classifications:   {stats['LLM']}")
    if stats["FALLBACK"]:
        print(f"Offline fallbacks:     {stats['FALLBACK']}  (marked method=FALLBACK -- provisional)")
    print(f"YES predictions:       {yes}")
    print(f"NO predictions:        {no}")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default=DEFAULT_INPUT, help=f"input CSV (default: {DEFAULT_INPUT})")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help=f"output CSV (default: {DEFAULT_OUTPUT})")
    parser.add_argument("--rubric", default=DEFAULT_RUBRIC, help=f"rubric file (default: {DEFAULT_RUBRIC})")
    parser.add_argument(
        "--offline", action="store_true",
        help="do not call the LLM; resolve ambiguous cases with the rubric tie-break (method=FALLBACK)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)

    try:
        rubric_text = load_rubric(Path(args.rubric))
        rows = load_snippets(Path(args.input))

        # Pre-flight: if the Gemini LLM will be needed, fail early with a clear message.
        if not args.offline:
            ambiguous = [r for r in rows if classify_with_rules(r["snippets"])[0] is None]
            if ambiguous and not os.getenv("GEMINI_API_KEY"):
                raise ClassifierError(
                    f"{len(ambiguous)} snippet(s) need the Gemini LLM but GEMINI_API_KEY is not set.\n"
                    f"  -> set GEMINI_API_KEY (and optionally MODEL_NAME), or\n"
                    f"  -> re-run with --offline to use the deterministic rubric tie-break."
                )

        stats = {"RULE": 0, "LLM": 0, "FALLBACK": 0}
        predictions = [
            build_prediction(row, rubric_text, offline=args.offline, stats=stats)
            for row in rows
        ]

        save_predictions(predictions, Path(args.output))
        print(f"Wrote {len(predictions)} predictions to {args.output}")
        print_summary(predictions, stats)
        return 0

    except ClassifierError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
