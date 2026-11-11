"""The Co-Pilot review screen: markup builders, the answer read back from returned HTML, and the lint for AI-written fragments."""
import re

import pytest

from scripts import review_screen as R

OPTIONS = [("Clear", "Clear: release"), ("Hold", "Hold for audit")]


def _after_reviewer(html, choose=None, note=None):
    """What the Form returns: the markup with the handlers' effect applied (the chosen option marked, the note as the textarea's text)."""
    if choose:
        html = re.sub(r' selected="selected"', "", html)
        html = html.replace(f'<option value="{choose}"', f'<option value="{choose}" selected="selected"')
    if note is not None:
        html = re.sub(r'(id="cp_note"[^>]*>).*?(</textarea>)', lambda m: m.group(1) + note + m.group(2), html, flags=re.S)
    return html


def test_decision_block_marks_only_the_default_and_carries_both_handlers():
    block = R.decision_block(OPTIONS, "Hold")
    assert block.count(' selected="selected"') == 1 and 'value="Hold" selected="selected"' in block
    assert f'oninput="{R.SELECT_HANDLER}"' in block and f'oninput="{R.TEXTAREA_HANDLER}"' in block
    assert 'id="cp_dec" name="cp_dec"' in block and 'id="cp_note" name="cp_note"' in block and R.PLACEHOLDER in block


@pytest.mark.parametrize("options,default", [([("A", "a")], "A"), ([("A", "a"), ("A", "b")], "A"), (OPTIONS, "Maybe")])
def test_decision_block_refuses_bad_options(options, default):
    with pytest.raises(ValueError):
        R.decision_block(options, default)


def test_untouched_screen_returns_the_safe_default_and_no_note():
    html = R.screen("Case 1", "PO 7", OPTIONS, "Hold", "<p>body</p>")
    assert R.parse_decision(html, ["Clear", "Hold"], "Hold") == "Hold"
    assert R.parse_note(html) == "N/A"


def test_a_changed_choice_and_note_are_read_back_whatever_the_attribute_order():
    html = R.screen("Case 1", "PO 7", OPTIONS, "Hold", "")
    back = _after_reviewer(html, choose="Clear", note="Checked with the buyer & fine <ok>")
    assert R.parse_decision(back, ["Clear", "Hold"], "Hold") == "Clear"
    assert R.parse_note(back) == "Checked with the buyer & fine <ok>"
    flipped = back.replace('value="Clear" selected="selected"', 'selected="selected" value="Clear"')
    assert R.parse_decision(flipped, ["Clear", "Hold"], "Hold") == "Clear"


def test_entities_in_the_returned_note_are_decoded_and_the_note_is_trimmed():
    html = '<textarea id="cp_note" name="cp_note" rows="3">  a &lt;b&gt; &amp; c  </textarea>'
    assert R.parse_note(html) == "a <b> & c"


def test_unclear_input_falls_back_to_the_default():
    assert R.parse_decision("", ["Clear", "Hold"], "Hold") == "Hold"
    assert R.parse_decision(None, ["Clear", "Hold"], "Hold") == "Hold"
    both = '<option value="Clear" selected="selected">x</option><option value="Hold" selected="selected">y</option>'
    assert R.parse_decision(both, ["Clear", "Hold"], "Hold") == "Hold"
    assert R.parse_note(None) == "N/A"


def test_text_is_escaped_and_dollar_signs_never_reach_the_markup():
    html = R.screen("A <b> & $5", "$x$", OPTIONS, "Hold", R.card("Amount $", R.esc("$1,200")))
    assert "$" not in html and "&lt;b&gt;" in html and "&#36;1,200" in html


def test_tabs_default_keys_are_the_tested_skeleton_and_a_second_set_is_distinct():
    t = R.tabs([("Case", "C"), ("Insights", "I")])
    assert 'id="cpt1" checked' in t and 'id="cpt2" style' in t and 'class="cp-l cl1" for="cpt1"' in t and 'class="cp-p cp2">I<' in t
    assert "#cpt1:checked~.cp1,#cpt2:checked~.cp2{display:block}" in t
    b = R.tabs([("X", "x"), ("Y", "y"), ("Z", "z")], key="b")
    assert 'name="cptb"' in b and "cp3b" in b and "cpt1:" not in b
    with pytest.raises(ValueError):
        R.tabs([("Only", "one")])


def test_pill_prefixes_and_colours():
    assert "● OK" in R.pill("OK", "green") and "background:#E6F4EA" in R.pill("OK", "green")
    assert "⚠ Late" in R.pill("Late", "orange") and "⚠" not in R.pill("n/a", "grey")
    with pytest.raises(ValueError):
        R.pill("x", "purple")


def test_review_form_is_one_readonly_untitled_rich_text_field():
    form = R.review_form("Review", height=1250)
    els = [c for r in form["form"]["rows"] for c in r["columns"]]
    assert len(els) == 1 and els[0]["id"] == "RichTextEditor0" and els[0]["type"] == "RichTextEditor"
    assert els[0]["readOnly"] is True and els[0]["hideToolbar"] is True and els[0]["label"] == ""
    assert els[0]["height"] == 1250 and form["form"]["properties"]["dimension"]["height"] == 1340
    assert form["form"]["properties"]["dimension"]["width"] == 900


def test_form_css_makes_the_editor_inner_areas_transparent():
    assert ".aa_field--richtexteditor *" in R.FORM_CSS and "transparent" in R.FORM_CSS


def test_lint_passes_a_clean_fragment_and_flags_each_problem():
    assert R.lint_fragment(R.card("Vendor", "Acme") + R.section("Audit", "<table><tr><td>x</td></tr></table>")) == []
    bad = "```html\n<script>x</script><img src=x onerror=alert(1)><input type=text><a href=\"javascript:x\">a</a><td contenteditable>$5$"
    found = " | ".join(R.lint_fragment(bad))
    for word in ("code fence", "dollar sign", "<script>", "<input>", "inline event handler", "javascript:", "contenteditable"):
        assert word in found


# ---- the optional live lookup (demo use) ----

def _live(**kw):
    args = dict(task_file_id="12345", input_name="sPoId", input_token="$sPoId$", output_name="sSapStatusText", label="Check live SAP status", value_label="PO status")
    args.update(kw)
    return R.live_lookup_block(**args)


def _script(block):
    return re.search(r'onerror="(.*?)"></div>', block, re.S).group(1)


def test_live_lookup_script_is_safe_inside_an_html_attribute_and_carries_only_the_two_tokens():
    js = _script(_live())
    assert '"' not in js and "&" not in js and js.count("$") == 4
    assert "$sLiveToken$" in js and "$sPoId$" in js and "botId:'12345'" in js and "values.sSapStatusText.string" in js
    assert "/v4/automations/deploy" in js and "/v3/activity/list" in js and "/v3/activity/execution/" in js


def test_live_lookup_script_parses_as_javascript():
    import shutil, subprocess, json
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    js = _script(_live())
    out = subprocess.run([node, "-e", f"new Function({json.dumps(js)})"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_live_lookup_block_has_the_button_spinner_and_cells_the_script_uses():
    block = _live()
    for ident in ("lv_btn", "lv_spin", "lv_state", "lv_val"):
        assert f'id="{ident}"' in block
    assert 'onclick="window.runLive()"' in block and "PO status" in block and "Check live SAP status" in block


@pytest.mark.parametrize("kw", [{"input_name": "s Po"}, {"output_name": "x.y"}, {"task_file_id": "1';alert(1)"}, {"input_token": "5"}, {"token_token": "$a$ $b$"}])
def test_live_lookup_refuses_values_that_could_break_out_of_the_script(kw):
    with pytest.raises(ValueError):
        _live(**kw)
