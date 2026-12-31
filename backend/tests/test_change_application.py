import pytest
from app.rules.change_application import find_removal_match


def test_exact_removal():
    items = [
        {"id": "1", "statement": "Email notifications"},
        {"id": "2", "statement": "Optional email notifications for administrators"},
    ]
    assert find_removal_match(items, "Email notifications")["id"] == "1"


def test_unique_phrase_match():
    items = [
        {"id": "1", "statement": "Customers receive SMS alerts"},
        {"id": "2", "statement": "Email notifications"},
    ]
    assert find_removal_match(items, "SMS alerts")["id"] == "1"


def test_ambiguous_removal():
    items = [
        {"id": "1", "statement": "Customer email notifications"},
        {"id": "2", "statement": "Administrator email notifications"},
    ]
    with pytest.raises(ValueError, match="Ambiguous"):
        find_removal_match(items, "email notifications")


def test_missing_removal():
    items = [{"id": "1", "statement": "Online payments"}]
    with pytest.raises(ValueError, match="not found"):
        find_removal_match(items, "SMS alerts")


def test_empty_removal():
    with pytest.raises(ValueError, match="empty"):
        find_removal_match([], "")
