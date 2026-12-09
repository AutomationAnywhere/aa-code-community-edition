from __future__ import annotations

from scripts.secret_patterns import find_secrets, find_secrets_in_prompt

# Built from pieces so this file never contains a complete secret-shaped literal.
HEX = "9f8e7d6c5b4a39281706f5e4d3c2b1a0"
AWS = "AKIA" + "IOSFODNN7EXAMPLQ"
GH = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
PEM = "-----BEGIN RSA PRIVATE " + "KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----"


def kinds(text):
    return {f.kind for f in find_secrets(text)}


def test_detects_well_known_shapes():
    assert "aws-access-key" in kinds(f"id = {AWS}")
    assert "github-token" in kinds(f"token {GH}")
    assert "private-key" in kinds(PEM)


def test_detects_keyword_assignment_with_high_entropy_value():
    assert "generic-secret" in kinds(f'api_key = "{HEX}"')
    assert "generic-secret" in kinds(f"password: {HEX}")


def test_ignores_placeholders_and_references():
    for text in ['api_key = "<your-api-key>"', "api_key = ${AA_API_KEY}", 'api_key = "' + "x" * 24 + '"',
                 'api_key = "REDACTED"', "api_key=api_key", 'api_key = os.environ["X"]']:
        assert not find_secrets(text), text


def test_ignores_low_entropy_and_short_values():
    assert not find_secrets('password = "aaaaaaaaaaaaaaaaaaaaaaaaaaaa"')
    assert not find_secrets('token = "short"')


def test_finding_never_exposes_the_secret():
    f = find_secrets(f'api_key = "{HEX}"')[0]
    assert HEX not in repr(f) and HEX not in f.preview


def test_prompt_detector_flags_key_pasted_next_to_the_word_key():
    assert find_secrets_in_prompt(f"here is my api key {HEX} please connect")
    assert find_secrets_in_prompt(f"my key is: {HEX}")


def test_prompt_detector_ignores_ordinary_prose_paths_and_urls():
    for text in ["build me a taskbot that reads an excel file", "the api key permission is missing for my role",
                 "see https://example.com/some/very/long/path/segment/abcdefghijklmnop",
                 "/Users/me/GitHub/aa-builder-plugin/scripts/aa_client.py is the file"]:
        assert not find_secrets_in_prompt(text), text


def test_ignores_function_calls_assigned_to_secret_named_variables():
    for text in ["self.path_token = secrets.token_urlsafe(16)", "api_key = os.environ.get_required_value('X')",
                 "token = generate_authentication_token_value()"]:
        assert not find_secrets(text), text


def test_ignores_lowercase_snake_case_identifiers_near_a_keyword():
    # Field names from API usage data sit right after the word "tokens"; they are code, not credentials.
    for text in ['cost = 5 * g(u, "output_tokens") + 2 * g(u, "cache_creation_input_tokens")',
                 'inp, cw = g(u, "input_tokens"), g(u, "cache_read_input_tokens")',
                 "the key is cache_creation_input_tokens in the usage block",
                 'token_field = "cache_creation_input_tokens"',
                 "password_reset_link_expiry_seconds = 3600"]:
        assert not find_secrets_in_prompt(text), text


def test_still_flags_random_keys_with_underscores_or_digits_near_a_keyword():
    mixed = "Ab3dE_f9Gh2Jk_m7Np4Qr_s8Tv1Xz"
    assert find_secrets_in_prompt(f"api key {mixed}")
    assert find_secrets_in_prompt(f"my key is a8f3k2_b7d9x1_c4e6m0_q5w2z9")
    assert "generic-secret" in kinds(f'api_key = "{mixed}"')
