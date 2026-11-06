import sys
sys.path.insert(0, "scripts")
from da_li import read_dw, write_dw, set_prompt, bump_version, check_li

SRC = "shed_order_form.dw"
li, meta, clusters = read_dw(SRC)

new_prompt = (
    "What is the company or business name of the customer who is PLACING this order, if one is given? "
    "It may appear near 'Ordered By' under a label like 'Company' or 'Business Name'. Do NOT return the "
    "vendor's own name printed in the letterhead or title at the top of the form (for example 'Shedworks "
    "Supply Co.') -- that is who is selling the parts, not the customer. Return the customer's company as "
    "written, e.g. 'Carter Builders LLC'. If the order was placed by an individual with no customer company "
    "listed, return nothing."
)
set_prompt(li, "company_name", new_prompt)
v = bump_version(li)
problems = check_li(li, clusters)
if problems:
    raise SystemExit("check failed: " + "; ".join(problems))
write_dw(SRC, li, clusters, meta)
print(f"updated company_name prompt, bumped to version {v}, wrote {SRC}")
