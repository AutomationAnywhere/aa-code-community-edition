"""The copy-paste skeletons in the build references must run: an example nobody executes rots."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
from scripts.build_catalog import load_catalog

ROOT = Path(__file__).resolve().parents[1]


def _block(doc):
    return re.search(r"```python\n(.*?)```", (ROOT / doc).read_text(), re.S).group(1)


@pytest.mark.skipif(not load_catalog(), reason="needs the catalog saved at onboarding")
def test_the_api_task_skeleton_builds_and_validates_clean():
    namespace = {}
    exec(compile(_block("skills/build/references/api-task-skeleton.md"), "api-task-skeleton", "exec"), namespace)
    assert namespace["problems"] == [] and [v["name"] for v in namespace["variables"]][:4] == ["sCountry", "sName", "bSuccess", "sErrorMessage"]
