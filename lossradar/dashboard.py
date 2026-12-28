"""Turn predictions.csv into a single-page alert board (dashboard.html)."""
import csv
import html
from pathlib import Path


def load(path="predictions.csv"):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def lane(row):
    """Failed or skipped LLM calls and low-confidence alerts go to a person."""
    if row["method"] == "FALLBACK":
        return "review"
    if row["predicted_label"] == "YES":
        return "alert" if row["confidence"] == "HIGH" else "review"
    return "ignored"


def card(row):
    decided = {"RULE": "rule", "LLM": "LLM", "FALLBACK": "not decided"}[row["method"]]
    return (f'<article><p>{html.escape(row["snippets"])}</p>'
            f'<small><b>Why:</b> {html.escape(row["reason"])} &middot; {decided}</small></article>')


def build(rows):
    lanes = [("alert", "Alerts"), ("review", "Needs review"), ("ignored", "Filtered out")]
    columns = ""
    for key, title in lanes:
        items = [r for r in rows if lane(r) == key]
        columns += f'<section class="{key}"><h2>{title} ({len(items)})</h2>{"".join(map(card, items))}</section>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>LossRadar</title><style>
body{{font:14px/1.45 system-ui,sans-serif;margin:24px;background:#f5f6f8;color:#17202a}}
main{{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));align-items:start}}
h1{{margin:0 0 16px}} h2{{font-size:15px;margin:0 0 10px;padding-bottom:6px;border-bottom:3px solid}}
.alert h2{{border-color:#c0392b}} .review h2{{border-color:#d68910}} .ignored h2{{border-color:#95a5a6}}
article{{background:#fff;border-radius:8px;padding:10px 12px;margin-bottom:10px}}
article p{{margin:0 0 6px}} small{{color:#5d6d7e}}
</style></head><body><h1>LossRadar: {len(rows)} news items</h1><main>{columns}</main></body></html>"""


if __name__ == "__main__":
    Path("dashboard.html").write_text(build(load()), encoding="utf-8")
    print("Wrote dashboard.html")
