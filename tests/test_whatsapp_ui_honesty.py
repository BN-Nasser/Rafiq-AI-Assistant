"""The WhatsApp tab must not dress a failure up as a state.

Two shapes of the same bug lived in ui/js/whatsapp-manager.js:

1. A read that failed rendered exactly like an empty account. The loaders
   swallowed the error and the tab showed "0 contacts / 0 groups" and
   "Off: replies follow group permissions", so an unreachable API looked
   like a quiet, healthy WhatsApp with nobody in it.
2. An error toast could carry the server's internal code or an exception
   name. api/routes/whatsapp.py answers some failures with a plain sentence
   and others with a code, and a few append the exception class after a
   colon ("bridge_unreachable: ConnectionError"), which the old fallback
   printed verbatim.

There is no JavaScript test runner in this repo, so these are source-shape
checks on the real file: they fail if the guarding is removed, not by
executing the browser code. The behaviour itself was checked by running the
file in node with a stubbed DOM and fetch.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = (ROOT / "ui" / "js" / "whatsapp-manager.js").read_text(encoding="utf-8")


def _block(start: str, end: str) -> str:
    i = UI.index(start)
    j = UI.index(end, i)
    return UI[i:j]


def _wx_errors() -> dict:
    body = _block("const WX_ERRORS = {", "};")
    return dict(re.findall(r"(\w+):\s*'((?:[^'\\]|\\.)*)'", body))


def test_failed_reads_are_remembered_not_turned_into_zero():
    for flag, loader in (
        ("contactsFailed", "async loadContacts()"),
        ("groupsFailed", "async loadGroups()"),
        ("settingsFailed", "async loadSettings()"),
    ):
        body = _block(loader, "\n    }\n")
        assert f"this.{flag} = !r.ok;" in body, f"{loader} does not record a failed read"
        # the data path must be gated on r.ok, not on the presence of r.data
        assert "r.ok && r.data" in body, f"{loader} still reads data from a failed response"


def test_failed_reads_change_what_the_tab_shows():
    assert "could not be loaded just now" in UI  # contacts and groups empty states
    assert "Status unknown: could not be checked just now" in UI  # pause switch
    assert "Some WhatsApp status could not be checked just now." in UI
    # the pause switch must not offer to be flipped when its state is unknown
    assert "this.settingsFailed ? 'disabled' : ''" in UI


def test_error_text_never_shows_a_raw_code_or_exception_name():
    body = _block("async _api(path", "\n    }\n")
    assert "detail.split(':')[0]" in body, "the code prefix is not stripped before the lookup"
    assert "bridge_http_\\d+" in body or r"bridge_http_\d+" in body, "status-suffixed bridge codes are not handled"
    assert "code === detail ? detail : ''" in body, "an unmapped detail is not held back"


def test_every_known_code_has_a_plain_sentence():
    errors = _wx_errors()
    for code in (
        "bridge_unreachable",
        "bridge_http",
        "bridge_bad_json",
        "bridge_bad_contacts",
        "empty_vcf",
        "send_not_allowed",
        "token_expired",
        "approval_mismatch",
        "bad_token",
        "empty_message",
        "empty_group",
    ):
        assert code in errors, f"{code} has no sentence"
        assert errors[code].strip().endswith("."), f"{code} is not a sentence"
        assert "_" not in errors[code], f"{code} sentence still contains an internal code"
