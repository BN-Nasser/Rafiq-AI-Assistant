"""Channel bots must fail closed: no configured IDs = ignore everyone."""
import os

from integrations.new_channels import _allowed_ids


def test_allowed_ids_parsing(monkeypatch):
    monkeypatch.setenv("TEST_IDS", " 123 , 456,789 ")
    assert _allowed_ids("TEST_IDS") == {"123", "456", "789"}


def test_allowed_ids_single(monkeypatch):
    monkeypatch.setenv("TEST_IDS", "42")
    assert _allowed_ids("TEST_IDS") == {"42"}


def test_allowed_ids_unset_is_empty(monkeypatch):
    monkeypatch.delenv("TEST_IDS_UNSET", raising=False)
    assert _allowed_ids("TEST_IDS_UNSET") == set()


def test_allowed_ids_blank_is_empty(monkeypatch):
    monkeypatch.setenv("TEST_IDS_BLANK", "  , ,")
    assert _allowed_ids("TEST_IDS_BLANK") == set()


def test_fail_closed_semantics():
    """The fail-closed contract: an empty configured set matches nobody."""
    assert "anyone" not in _allowed_ids("TEST_IDS_DEFINITELY_UNSET")
