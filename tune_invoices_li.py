import sys
sys.path.insert(0, "scripts")
from da_li import read_dw, write_dw, check_li, find_field

SRC = "invoices_li.dw"
li, meta, clusters = read_dw(SRC)

DATE_FIELDS = ["invoice_date", "due_date", "ship_date"]
NUMBER_FIELDS = ["subtotal", "tax_rate", "tax_amount", "total_amount", "freight"]
REQUIRED_FIELDS = ["invoice_number", "invoice_date", "vendor_name", "total_amount"]

for name in DATE_FIELDS:
    f = find_field(li, name)
    f["isNormalizationEnabled"] = True
    f["normalizationFormat"] = "MM/DD/YYYY"

for name in NUMBER_FIELDS:
    f = find_field(li, name)
    f["isNormalizationEnabled"] = True
    f["normalizationFormat"] = ""

for name in REQUIRED_FIELDS:
    f = find_field(li, name)
    f["isRequired"] = True

problems = check_li(li, clusters)
if problems:
    raise SystemExit("check failed: " + "; ".join(problems))
write_dw(SRC, li, clusters, meta)
print(f"normalized {DATE_FIELDS + NUMBER_FIELDS}, required {REQUIRED_FIELDS}, wrote {SRC}")
