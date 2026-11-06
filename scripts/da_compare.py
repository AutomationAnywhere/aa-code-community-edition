#!/usr/bin/env python3
"""Compare Document Automation extraction results against truth data and write a markdown delta report.

Reads every CSV in `<results>/Success/` and `<results>/Invalid/` (the process writes them there; names look like
`<uuid>_<original filename>.csv`) and a truth workbook (.xlsx). Writes `<results>/delta_<timestamp>.md` containing only
what differs, so a tuning iteration reads a small file instead of every CSV and the workbook.

Truth workbook layouts (see references/truth-data-guide.md section 5):
  per-document tabs (default): each tab has A1 = source filename, A2 = summary, a "Form Fields" block (Field | Truth
      Value | Notes) and a "Table Line Items" block (Row # | description | amount | Notes)
  consolidated: a `Fields` sheet with a `Document` column and one row per document; any other sheet with a
      `Document` column is treated as a table (one row per line item)

Matching: a CSV column is paired with a truth field when their names match after lowercasing and dropping
non-alphanumerics (`Invoice Number` == `invoice_number`). Override or extend with --map map.json
({"csv_column": "Truth Label"}). Numbers compare within 0.01, percentages within 0.0001, text ignores case, whitespace
and trivial punctuation. Cosmetic differences (date zero-padding, 169.6 vs 169.60, spacing around separators) are not
failures. A truth cell of `?` means "unverified" and is listed separately.

  python3 scripts/da_compare.py --results "extracted results" --truth "truth data/truth.xlsx"
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

NUMBER_TOL = 0.01
PERCENT_TOL = 0.0001
BLANKS = {"", "n/a", "null", "none", "-"}
CSV_NAME = re.compile(r"^[0-9a-fA-F-]{8,}_(.+)\.csv$")


def key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def is_blank(v) -> bool:
    return v is None or str(v).strip().lower() in BLANKS


def to_number(v):
    """Parse money/number strings ("$1,234.56", "(1,234.56)", "1234.56 CR"). Strict on purpose: identifiers such as
    "09177L01" must stay text, so anything with other letters or symbols returns None."""
    if is_blank(v):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    neg = s.startswith("(") and s.endswith(")")
    s = re.sub(r"\bCR\b", "", s.strip("()"), flags=re.I)
    s = s.replace("$", "").replace(",", "").replace(" ", "")
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    n = float(s)
    return -n if neg else n


def text_norm(x) -> str:
    return re.sub(r"[.,]", "", re.sub(r"\s+", " ", str(x or "").strip().lower()))


def text_eq(a, b) -> bool:
    return text_norm(a) == text_norm(b)


def contains(h, n) -> bool:
    n = text_norm(n)
    return bool(n) and n in text_norm(h)


def same_date(a, b) -> bool:
    def parts(x):
        m = re.fullmatch(r"\s*(\d{1,4})[/\-.](\d{1,2})[/\-.](\d{1,4})\s*", str(x))
        return tuple(int(g) for g in m.groups()) if m else None
    pa, pb = parts(a), parts(b)
    return pa is not None and pa == pb


@dataclass
class Truth:
    filename: str
    sheet: str = ""
    summary: str = ""
    fields: dict = field(default_factory=dict)
    lines: list = field(default_factory=list)      # (description, amount)


def load_truth(path: Path) -> dict:
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    docs: dict = {}
    if "Fields" in wb.sheetnames:                  # consolidated layout
        rows = list(wb["Fields"].iter_rows(values_only=True))
        hdr = [str(c or "") for c in rows[0]]
        for r in rows[1:]:
            if not r or not r[0]:
                continue
            t = Truth(str(r[0]).strip(), "Fields")
            t.fields = {hdr[i]: r[i] for i in range(1, len(hdr)) if hdr[i]}
            docs[t.filename] = t
        for name in wb.sheetnames:
            if name in ("Fields", "_meta", "Legend", "Index"):
                continue
            rows = list(wb[name].iter_rows(values_only=True))
            if not rows or "document" not in key(rows[0][0] or ""):
                continue
            for r in rows[1:]:
                if r and r[0] and str(r[0]).strip() in docs:
                    desc = r[1] if len(r) > 1 else ""
                    amt = to_number(r[2]) if len(r) > 2 else None
                    docs[str(r[0]).strip()].lines.append((str(desc or ""), amt))
        return docs
    for name in wb.sheetnames:                      # per-document tabs
        if name in ("Legend", "Index", "_meta"):
            continue
        ws = wb[name]
        fn = ws["A1"].value
        if not isinstance(fn, str) or not fn.strip():
            continue
        t = Truth(fn.strip(), name, str(ws["A2"].value or ""))
        section = None
        for row in ws.iter_rows(min_row=3, values_only=True):
            if not row or all(c is None for c in row):
                continue
            first = row[0].strip() if isinstance(row[0], str) else row[0]
            if first == "Form Fields":
                section = "form"; continue
            if first == "Table Line Items":
                section = "table"; continue
            if first in ("Field", "Row #"):
                continue
            if section == "form" and isinstance(first, str) and first:
                t.fields[first] = row[1] if len(row) > 1 else None
            elif section == "table" and (isinstance(first, int) or (isinstance(first, str) and first.isdigit())):
                t.lines.append((str((row[1] if len(row) > 1 else "") or ""), to_number(row[2]) if len(row) > 2 else None))
        docs[t.filename] = t
    return docs


@dataclass
class Extraction:
    fields: dict
    lines: list


def load_csvs(folder: Path, table_cols: tuple) -> tuple:
    out, names = {}, set()
    if not folder.is_dir():
        return out, names
    for p in sorted(folder.glob("*.csv")):
        m = CSV_NAME.match(p.name)
        if not m:
            continue
        rows = list(csv.DictReader(p.open(newline="", encoding="utf-8-sig")))
        base = m.group(1)
        fn = base if re.search(r"\.[A-Za-z0-9]{2,4}$", base) else base + ".pdf"
        names.add(fn)
        if not rows:
            out[fn] = Extraction({}, [])
            continue
        d, a = table_cols
        out[fn] = Extraction({k: v for k, v in rows[0].items() if k not in (d, a)},
                             [((r.get(d) or "").strip(), to_number(r.get(a))) for r in rows
                              if (r.get(d) or "").strip() or to_number(r.get(a)) is not None])
    return out, names


def compare_field(label: str, t, e):
    """-> (status, note). status: match | mismatch | extra | unverified"""
    if isinstance(t, str) and t.strip() == "?":
        return "unverified", "truth flagged uncertain"
    tb, eb = is_blank(t), is_blank(e)
    if tb and eb:
        return "match", ""
    if tb:
        n = to_number(e)
        if n is not None and n == 0:
            return "match", "extracted 0 ~ blank"
        return "extra", "truth blank; extractor returned a value"
    if eb:
        return "mismatch", "missing in extraction"
    if "%" in label:
        a, b = to_number(t), to_number(e)
        if a is not None and b is not None:
            return ("match", "") if abs(a - b) <= PERCENT_TOL else ("mismatch", f"percent diff ({a} vs {b})")
    a, b = to_number(t), to_number(e)
    if a is not None and b is not None:
        if abs(abs(a) - abs(b)) <= NUMBER_TOL:
            return ("match", "") if (a < 0) == (b < 0) else ("match", f"sign differs (truth {a}, extracted {b})")
        return "mismatch", f"numeric diff (truth {a}, extracted {b})"
    if text_eq(t, e) or same_date(t, e):
        return "match", ""
    if contains(e, t) or contains(t, e):
        return "match", "format differs but consistent"
    return "mismatch", ""


def compare_table(truth_lines: list, ext_lines: list):
    t_left, e_left, matched = list(truth_lines), list(ext_lines), []
    for t in list(t_left):
        if t[1] is None:
            continue
        for i, e in enumerate(e_left):
            if e[1] is not None and abs(t[1] - e[1]) <= NUMBER_TOL:
                matched.append((t, e, text_eq(t[0], e[0]) or contains(e[0], t[0]) or contains(t[0], e[0])))
                t_left.remove(t)
                e_left.pop(i)
                break
    return matched, t_left, e_left


def fmt(v) -> str:
    if v is None or str(v).strip() == "":
        return "_(blank)_"
    if isinstance(v, float):
        return f"{int(v):,}" if v == int(v) else f"{v:,.2f}"
    return str(v).strip()


def run(results: Path, truth_path: Path, mapping: dict, table_cols: tuple) -> tuple:
    truth = load_truth(truth_path)
    success, _ = load_csvs(results / "Success", table_cols)
    _, invalid = load_csvs(results / "Invalid", table_cols)
    lines = ["# Extraction vs truth: delta report", "", f"_Generated {datetime.now():%Y-%m-%d %H:%M}_", ""]
    in_queue = [f for f in truth if f not in success and f not in invalid]
    lines.append(f"**Corpus:** {len(truth)} truth docs, {len(success)} extracted (Success), {len(invalid)} Invalid, "
                 f"{len(in_queue)} not yet in Success or Invalid (likely in the Validator queue)")
    lines.append("")
    if invalid:
        lines += ["## Invalid (failed to extract)", ""] + [f"- `{f}`" for f in sorted(invalid)] + [""]
    if in_queue:
        lines += ["## In Validator queue / no Success CSV yet", ""] + [f"- `{f}`" for f in sorted(in_queue)] + [""]
    lines += ["## Per-document deltas", ""]
    tally: dict = {}
    clean = []
    for fn, t in truth.items():
        ex = success.get(fn)
        if ex is None:
            continue
        ex_by_key = {key(k): k for k in ex.fields}
        pairs = []
        for label in t.fields:
            col = next((c for c, lab in mapping.items() if lab == label and c in ex.fields), None) or ex_by_key.get(key(label))
            pairs.append((label, t.fields[label], ex.fields.get(col) if col else None, col is not None))
        deltas = []
        for label, tv, ev, found in pairs:
            if not found and not is_blank(tv):
                status, note = "mismatch", "no matching CSV column (check names or --map)"
            elif not found:
                continue
            else:
                status, note = compare_field(label, tv, ev)
            s = tally.setdefault(label, [0, 0])
            s[1] += 1
            s[0] += status == "match" or status == "unverified"
            deltas.append((label, tv, ev, status, note))
        bad = [d for d in deltas if d[3] in ("mismatch", "extra")]
        unv = [d for d in deltas if d[3] == "unverified" and not is_blank(d[2])]
        fmt_notes = [d for d in deltas if d[3] == "match" and d[4]]
        matched, miss, extra = compare_table(t.lines, ex.lines) if t.lines else ([], [], [])
        desc_off = [m for m in matched if not m[2]]
        if not (bad or unv or fmt_notes or miss or extra or desc_off):
            clean.append(fn)
            continue
        lines += [f"### `{fn}`" + (f" ({t.sheet})" if t.sheet else ""), ""]
        if t.summary:
            lines += [f"_{t.summary}_", ""]
        if bad:
            lines += [f"**Mismatches ({len(bad)}):**", "", "| Field | Truth | Extracted | Note |", "|---|---|---|---|"]
            lines += [f"| {d[0]} | {fmt(d[1])} | {fmt(d[2])} | {d[4]} |" for d in bad] + [""]
        if unv:
            lines += ["**Unverified truth (`?`) where the extractor returned a value:**", ""]
            lines += [f"- {d[0]}: extracted {fmt(d[2])}" for d in unv] + [""]
        if fmt_notes:
            lines += ["**Matches with a note:** " + "; ".join(f"{d[0]} ({d[4]})" for d in fmt_notes), ""]
        if miss or extra or desc_off:
            lines += [f"**Table:** {len(matched)}/{len(t.lines)} truth rows matched by amount"]
            lines += [f"- missing: {d or '(no description)'} = {fmt(a)}" for d, a in miss]
            lines += [f"- extra row: {d or '(no description)'} = {fmt(a)}" for d, a in extra]
            lines += [f"- amount matched, description differs: truth `{m[0][0]}` vs extracted `{m[1][0]}`"
                      for m in desc_off] + [""]
    lines += ["## Clean documents", "", ", ".join(f"`{f}`" for f in clean) if clean else "_(none)_", ""]
    lines += ["## Field accuracy", "", "| Field | Matched | Compared | Accuracy |", "|---|---|---|---|"]
    for label, (ok, n) in sorted(tally.items(), key=lambda kv: kv[1][0] / max(kv[1][1], 1)):
        lines.append(f"| {label} | {ok} | {n} | {100 * ok / n:.0f}% |")
    lines.append("")
    return "\n".join(lines), tally


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="extracted results", help="folder holding Success/ and Invalid/")
    ap.add_argument("--truth", required=True, help="truth workbook (.xlsx)")
    ap.add_argument("--map", help="JSON file {csv_column: truth label}")
    ap.add_argument("--table-description", default="description", help="CSV column holding line-item descriptions")
    ap.add_argument("--table-amount", default="total_price", help="CSV column holding line-item amounts")
    ap.add_argument("--out", help="report path (default: <results>/delta_<timestamp>.md)")
    a = ap.parse_args(argv)
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        print("openpyxl is required: pip install openpyxl", file=sys.stderr)
        return 1
    results = Path(a.results)
    mapping = json.loads(Path(a.map).read_text(encoding="utf-8")) if a.map else {}
    report, tally = run(results, Path(a.truth), mapping, (a.table_description, a.table_amount))
    out = Path(a.out) if a.out else results / f"delta_{datetime.now():%Y%m%d_%H%M%S}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    ok = sum(v[0] for v in tally.values())
    n = sum(v[1] for v in tally.values())
    print(f"wrote {out}  ({ok}/{n} field comparisons matched)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
