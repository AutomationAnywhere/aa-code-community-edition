"""Generate fake shed-parts order form PDFs for smoke-testing the ShedPartsOrderForm learning instance."""
import os
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

OUT_DIR = os.path.join(os.path.dirname(__file__), "test_docs")
os.makedirs(OUT_DIR, exist_ok=True)

styles = getSampleStyleSheet()
title_style = ParagraphStyle("title", parent=styles["Title"], fontSize=18, spaceAfter=4)
sub_style = ParagraphStyle("sub", parent=styles["Normal"], fontSize=9, textColor=colors.grey)
label_style = ParagraphStyle("label", parent=styles["Normal"], fontSize=10, spaceAfter=2)
note_style = ParagraphStyle("note", parent=styles["Normal"], fontSize=10, spaceBefore=10)


def build_form(filename, header, line_items, notes=None):
    path = os.path.join(OUT_DIR, filename)
    doc = SimpleDocTemplate(path, pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    flow = []
    flow.append(Paragraph("Shedworks Supply Co.", title_style))
    flow.append(Paragraph("Shed Parts Order Form", sub_style))
    flow.append(Spacer(1, 12))

    for label, value in header:
        flow.append(Paragraph(f"<b>{label}:</b> {value}", label_style))
    flow.append(Spacer(1, 14))

    table_data = [["Part #", "Description", "Qty", "Unit"]] + line_items
    t = Table(table_data, colWidths=[1.1 * inch, 3.3 * inch, 0.8 * inch, 0.9 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2b2b2b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f4")]),
    ]))
    flow.append(t)

    if notes:
        flow.append(Paragraph(f"<b>Notes:</b> {notes}", note_style))

    doc.build(flow)
    print("wrote", path)


# 1. Complete order, company customer
build_form(
    "order_complete_1_johnson_shedco.pdf",
    [
        ("Order #", "ORD-10452"),
        ("Order Date", "03/14/2026"),
        ("Ordered By", "Mark Johnson"),
        ("Company", "Johnson Backyard Builds LLC"),
        ("Ship To", "142 Birch Lane, Dayton, OH 45402"),
        ("Requested Ship Date", "04/01/2026"),
    ],
    [
        ["SHD-2x4-08", "2x4x8 pressure-treated lumber", "24", "each"],
        ["SHD-PLY-4x8", "4x8 pressure-treated plywood sheet", "6", "sheet"],
        ["SHD-SCR-GAL100", "Galvanized roofing screws, box of 100", "3", "box"],
        ["SHD-HNG-DR01", "Shed door hinge kit", "2", "each"],
        ["SHD-SHN-ASP", "Asphalt shingle bundle", "5", "bundle"],
    ],
    notes="Leave materials at side gate if no one is home. Call ahead 30 minutes before delivery.",
)

# 2. Complete order, individual customer, no company
build_form(
    "order_complete_2_smith_individual.pdf",
    [
        ("Order #", "ORD-10487"),
        ("Order Date", "03/20/2026"),
        ("Ordered By", "Rebecca Smith"),
        ("Ship To", "88 Maple Court, Kettering, OH 45429"),
        ("Requested Ship Date", "03/28/2026"),
    ],
    [
        ["SHD-2x6-10", "2x6x10 pressure-treated lumber", "10", "each"],
        ["SHD-PLY-4x8", "4x8 pressure-treated plywood sheet", "4", "sheet"],
        ["SHD-WIN-24x36", "24x36 vinyl shed window", "1", "each"],
        ["SHD-PNT-WHT5", "Exterior white paint, 5 gallon", "1", "each"],
    ],
    notes=None,
)

# 3. Missing data: no order number, no ship-to address
build_form(
    "order_missing_1_no_order_number_no_address.pdf",
    [
        ("Order Date", "03/22/2026"),
        ("Ordered By", "Dave Alvarez"),
        ("Company", "Alvarez Contracting"),
        ("Requested Ship Date", "04/05/2026"),
    ],
    [
        ["SHD-2x4-08", "2x4x8 pressure-treated lumber", "30", "each"],
        ["SHD-SCR-GAL100", "Galvanized roofing screws, box of 100", "4", "box"],
        ["SHD-HNG-DR01", "Shed door hinge kit", "3", "each"],
    ],
    notes="Customer will call to confirm delivery address before shipping.",
)

# 4. Missing data: blank quantity on one line, missing description on another, no requested ship date
build_form(
    "order_missing_2_blank_qty_and_description.pdf",
    [
        ("Order #", "ORD-10502"),
        ("Order Date", "03/25/2026"),
        ("Ordered By", "Priya Natarajan"),
        ("Ship To", "27 Hollow Creek Dr, Centerville, OH 45459"),
    ],
    [
        ["SHD-2x4-08", "2x4x8 pressure-treated lumber", "", "each"],
        ["SHD-PLY-4x8", "", "5", "sheet"],
        ["SHD-SHN-ASP", "Asphalt shingle bundle", "6", "bundle"],
    ],
    notes="Quantity on lumber line to be confirmed by phone; description on plywood line unreadable on fax copy.",
)

print("done")
