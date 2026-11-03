from scripts.publish_release import release_notes

LOG = "# Changelog\n\n## 1.2.0\n- new thing\n- other\n\n## 1.1.0\n- old\n"


def test_release_notes_returns_only_that_versions_section():
    assert release_notes(LOG, "1.2.0") == "- new thing\n- other"
    assert release_notes(LOG, "1.1.0") == "- old"


def test_release_notes_missing_version_is_empty():
    assert release_notes(LOG, "9.9.9") == ""
