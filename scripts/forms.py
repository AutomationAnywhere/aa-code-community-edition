"""Build Control Room forms (`application/vnd.aa.form`) natively, with no AA Code MCP.

A form is a title, rows of elements, and rules. Shapes were read from forms the Control Room editor saved (TextBox, TextArea, Label,
RichTextEditor, Date) and checked field for field against the recorded start form (`tests/fixtures/process/start_form_one_textbox.json`).
A form is used by a Process: a start form that opens a request, or a Form step that sends a person a screen midway (an exception to review).
Values go in and out through the element ids: a Form step's `inputVariables` set an element's value, and later steps read
`$&<FormStepAnchor>{output}{<element id>}$`. `form_variables` makes the step's variable list from the form.

    form = new_form("Review invoice exception", [
        label("Label0", "Invoice needs a decision"),
        textbox("TextBox0", "Vendor", read_only=True),
        textarea("TextArea0", "Reason it stopped", read_only=True),
        textarea("TextArea1", "Your comment")])
    form_id = create_form(client, "InvoiceReview", parent_folder_id, form)
"""
import copy

_FORM_VERSION = "2.1"


def _base(element_type, element_id, label, default="", **extra):
    el = {"type": element_type, "fieldType": element_type, "id": element_id, "label": label, "defaultValue": default,
          "toolTip": "", "hintText": "", "mandatory": False, "hidden": False, "readOnly": False, "width": 100}
    el.update(extra)
    return el


def textbox(element_id, label, default="", hint="", mandatory=False, read_only=False, hidden=False) -> dict:
    """A single-line text field. Read-only is how a form shows a value to a person (a vendor name, an amount) without letting them edit it."""
    el = _base("TextBox", element_id, label, default, minLength=-1, maxLength=-1, masked=False, regex="", regexErrorMessage="", validationType="standard")
    el.update(hintText=hint, mandatory=mandatory, readOnly=read_only, hidden=hidden)
    return el


def textarea(element_id, label, default="", hint="", mandatory=False, read_only=False, hidden=False, height=64) -> dict:
    """A multi-line text field (a comment, a reason, a long value)."""
    el = _base("TextArea", element_id, label, default, minLength=-1, maxLength=-1, height=height)
    el.update(hintText=hint, mandatory=mandatory, readOnly=read_only, hidden=hidden)
    return el


def label(element_id, text, size=18, bold=True, align="LEFT", color="#000000") -> dict:
    """Display-only text (a heading or an instruction). It is not a variable: nothing goes in or out."""
    el = _base("Label", element_id, text)
    el.pop("mandatory"); el.pop("readOnly"); el.pop("hintText")
    el["properties"] = {"textAlignment": align, "emphasis": "BOLD" if bold else "NORMAL", "font": {"size": size, "color": color}}
    return el


def richtext(element_id, label_text, default="", height=400, read_only=True, hide_toolbar=True) -> dict:
    """A rich text field. It renders HTML, so a results screen is one of these with an HTML fragment as its value."""
    el = _base("RichTextEditor", element_id, label_text, default, minLength=-1, maxLength=-1, height=height, autoFocusEnd=False,
               hideToolbar=hide_toolbar, elementError=False)
    el["readOnly"] = read_only
    return el


def date(element_id, label_text, default="", mandatory=False, date_format="MM/DD/YYYY") -> dict:
    el = _base("Date", element_id, label_text, default, defaultValueCheck=False, dateFormat=date_format, displayFormat="static",
               dateInputType="LOCALE_DATE", useSystemValue=False)
    el["mandatory"] = mandatory
    return el


_NO_VARIABLE = {"Label", "Image"}


def new_form(title: str, elements: list, width: int = 600, height: int = 600) -> dict:
    """A form with one element per row, in order. Element ids must be unique."""
    ids = [e["id"] for e in elements]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise ValueError(f"form element id(s) used twice: {', '.join(dup)}")
    return {"form": {
        "properties": {"title": title, "dimension": {"height": height, "width": width, "displayHeight": height},
                       "font": {"fontType": "System", "fontSize": "MEDIUM"}, "closeOnEndMachine": False,
                       "minimizeOnEndMachine": False, "hiddenElements": [], "brandLogos": [], "logoCount": "Zero"},
        "position": {"isFormPreviewCentered": False, "startX": 650, "startY": 10, "formPlacement": "TOP_LEFT"},
        "meta": {"version": _FORM_VERSION}, "rules": [], "documentElement": {},
        "rows": [{"columns": [copy.deepcopy(e)]} for e in elements], "styles": {}}}


def elements(form: dict) -> list:
    return [col for row in form["form"]["rows"] for col in row.get("columns", [])]


def form_variables(form: dict) -> list:
    """The variables a Process step lists for this form: one per input element (labels carry no value), each both an input (set it
    from an earlier step) and an output (read what the person typed)."""
    return [{"name": e["id"], "type": "STRING", "description": e.get("label", ""), "elementType": e["type"], "input": True, "output": True}
            for e in elements(form) if e["type"] not in _NO_VARIABLE]


def create_form(client, name: str, parent_folder_id, form: dict, description: str = "") -> str:
    """Create the form file in the private workspace, save its content, and return its id."""
    file_id = client.create_bot(name, description, str(parent_folder_id), "form")
    client.save_bot_content(file_id, form, "form")
    return file_id
