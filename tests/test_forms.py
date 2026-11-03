"""Native form building: the shapes were read from editor-saved forms (TextBox, TextArea, Label, RichTextEditor, Date)."""
import json
import os

import pytest

from scripts import forms as F

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "process", "start_form_one_textbox.json")


def test_a_new_form_matches_the_shape_the_editor_saves():
    saved = json.load(open(FIXTURE))
    mine = F.new_form("Start", [F.textbox("TextBox0", "Input Number")])
    assert set(mine["form"]) == set(saved["form"])
    assert mine["form"]["properties"].keys() == saved["form"]["properties"].keys()
    assert mine["form"]["meta"] == saved["form"]["meta"]
    assert mine["form"]["rows"][0]["columns"][0] == saved["form"]["rows"][0]["columns"][0]      # field for field


def test_each_element_is_its_own_row_in_order():
    form = F.new_form("T", [F.label("Label0", "Heading"), F.textbox("TextBox0", "Name"), F.textarea("TextArea0", "Why")])
    assert [r["columns"][0]["id"] for r in form["form"]["rows"]] == ["Label0", "TextBox0", "TextArea0"]


def test_duplicate_element_ids_are_refused():
    with pytest.raises(ValueError, match="TextBox0"):
        F.new_form("T", [F.textbox("TextBox0", "A"), F.textbox("TextBox0", "B")])


def test_form_variables_list_every_input_element_and_skip_labels():
    form = F.new_form("T", [F.label("Label0", "Heading"), F.textbox("TextBox0", "Vendor", read_only=True), F.textarea("TextArea0", "Comment")])
    assert F.form_variables(form) == [
        {"name": "TextBox0", "type": "STRING", "description": "Vendor", "elementType": "TextBox", "input": True, "output": True},
        {"name": "TextArea0", "type": "STRING", "description": "Comment", "elementType": "TextArea", "input": True, "output": True}]


def test_read_only_and_mandatory_flags_are_set():
    box = F.textbox("TextBox0", "Vendor", read_only=True, mandatory=True, default="Acme")
    assert box["readOnly"] is True and box["mandatory"] is True and box["defaultValue"] == "Acme"


def test_rich_text_and_date_elements_have_their_editor_types():
    assert F.richtext("RichTextEditor0", "Summary")["type"] == "RichTextEditor"
    assert F.date("Date0", "Due")["type"] == "Date"


def test_forms_and_processes_have_save_targets():
    from scripts.aa_client import content_type_for_target
    assert content_type_for_target("form") == "application/vnd.aa.form"
    assert content_type_for_target("process") == "application/vnd.aa.workflow"


def test_create_form_makes_the_file_then_saves_the_content():
    calls = []

    class Client:
        def create_bot(self, name, description, parent_folder_id, target):
            calls.append(("create", name, description, parent_folder_id, target)); return "77"

        def save_bot_content(self, file_id, content, target="api_task"):
            calls.append(("save", file_id, content, target)); return {}

    form = F.new_form("T", [F.textbox("TextBox0", "A")])
    assert F.create_form(Client(), "Review", "5", form, description="d") == "77"
    assert calls == [("create", "Review", "d", "5", "form"), ("save", "77", form, "form")]
