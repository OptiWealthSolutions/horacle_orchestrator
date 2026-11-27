from datetime import datetime

from orchestrator import refresh

H = (7, 12, 20)


def test_due_slot_before_first_is_none():
    assert refresh.due_slot(H, datetime(2026, 11, 27, 6, 59)) is None


def test_due_slot_is_last_past_hour():
    assert refresh.due_slot(H, datetime(2026, 11, 27, 7, 0)) == "2026-11-27 07:00"
    assert refresh.due_slot(H, datetime(2026, 11, 27, 13, 5)) == "2026-11-27 12:00"
    assert refresh.due_slot(H, datetime(2026, 11, 27, 23, 59)) == "2026-11-27 20:00"


def test_next_slot_rolls_to_tomorrow():
    assert refresh.next_slot(H, datetime(2026, 11, 27, 12, 0)) == "2026-11-27 20:00"
    assert refresh.next_slot(H, datetime(2026, 11, 27, 21, 0)) == "2026-11-28 07:00"


def test_registry_reads_refresh_hours():
    from orchestrator import registry
    assert registry.load().refresh_hours == H
