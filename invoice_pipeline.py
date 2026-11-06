import os
import csv
import glob
import json

INVOICE_EXTS = (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff")

# The AA Python package calls one function per ExecuteFunction step, passing at most one argument, but every
# function here needs the input folder. list_invoice_files(folder) is always the first call in a run, so it
# stashes the folder in a module-level global that note_needs_review()/merge_results() (no folder argument
# available to them) read back -- state persists for the life of the Open/Execute.../Close session.
_FOLDER = None


def list_invoice_files(folder):
    global _FOLDER
    _FOLDER = folder
    files = sorted(
        f for f in os.listdir(folder)
        if f.lower().endswith(INVOICE_EXTS) and os.path.isfile(os.path.join(folder, f))
    )
    return "\n".join(files)


def note_needs_review(file_name):
    os.makedirs(os.path.join(_FOLDER, "results"), exist_ok=True)
    with open(os.path.join(_FOLDER, "results", "_needs_review.txt"), "a", encoding="utf-8") as fh:
        fh.write(file_name + "\n")
    return "ok"


def merge_results(_unused=None):
    folder = _FOLDER
    extract_folder = os.path.join(folder, "results", "_extraction")
    out_path = os.path.join(folder, "results", "invoice_results.csv")
    rows = []
    header = None
    for sub in ("Success", "Failed"):
        subdir = os.path.join(extract_folder, sub)
        if not os.path.isdir(subdir):
            continue
        for csv_file in sorted(glob.glob(os.path.join(subdir, "*.csv"))):
            with open(csv_file, newline="", encoding="utf-8") as fh:
                rows_in = list(csv.reader(fh))
            if not rows_in:
                continue
            h, *data = rows_in
            if header is None:
                header = h + ["source_status", "source_file"]
            src_name = os.path.basename(csv_file)
            for r in data:
                rows.append(r + [sub, src_name])

    review_path = os.path.join(folder, "results", "_needs_review.txt")
    needs_review = []
    if os.path.isfile(review_path):
        with open(review_path, encoding="utf-8") as fh:
            needs_review = [line.strip() for line in fh if line.strip()]

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if header:
            writer.writerow(header)
        writer.writerows(rows)

    global _RESULTS_CSV_PATH
    _RESULTS_CSV_PATH = out_path
    return json.dumps({
        "rows": len(rows),
        "path": out_path,
        "needs_review_count": len(needs_review),
        "needs_review_files": needs_review,
    })


_RESULTS_CSV_PATH = ""


def get_results_csv_path(_unused=None):
    """Plain-string accessor so the bot doesn't need a second JSON session just to read merge_results()'s path."""
    return _RESULTS_CSV_PATH
