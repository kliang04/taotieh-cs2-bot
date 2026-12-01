"""Unit tests for SQLite repository (players, events/RSVPs, matches & stats)."""

from __future__ import annotations

from pathlib import Path
from taotieh_bot.database import Database


def test_player_crud_and_roster_ordering(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    db.init_schema_sync()

    p1 = db.upsert_player_sync(
        guild_id=100,
        user_id=1,
        ign="Alpha",
        squad="Main",
        role="IGL",
        elo=2100,
        steam_url="https://steamcommunity.com/id/example1",
    )
    assert p1.ign == "Alpha"
    assert p1.elo == 2100

    # Updating without optional elo/steam preserves previous values via COALESCE
    p1_updated = db.upsert_player_sync(
        guild_id=100,
        user_id=1,
        ign="Alpha_KCL",
        squad="Main",
        role="IGL",
    )
    assert p1_updated.ign == "Alpha_KCL"
    assert p1_updated.elo == 2100
    assert p1_updated.steam_url == "https://steamcommunity.com/id/example1"

    db.upsert_player_sync(
        guild_id=100, user_id=2, ign="Bravo", squad="Main", role="AWPer", elo=2450
    )
    db.upsert_player_sync(
        guild_id=100, user_id=3, ign="Charlie", squad="Academy", role="Entry", elo=1750
    )

    main_players = db.list_players_sync(100, squad="Main")
    assert [p.ign for p in main_players] == ["Bravo", "Alpha_KCL"]

    assert db.remove_player_sync(100, 3) is True
    assert db.remove_player_sync(100, 999) is False
    assert len(db.list_players_sync(100)) == 2


def test_events_and_rsvps_flow(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    db.init_schema_sync()

    ev = db.create_event_sync(
        guild_id=100,
        title="vs UCL BO3 Scrim",
        event_type="Scrim",
        scheduled_time="Friday 20:00 UK",
        creator_id=10,
        max_players=5,
        target_squad="Main",
    )
    db.attach_event_message_sync(ev.id, channel_id=555, message_id=88888)

    loaded = db.get_event_by_message_sync(88888)
    assert loaded is not None
    assert loaded.id == ev.id
    assert loaded.channel_id == 555

    db.set_rsvp_sync(ev.id, user_id=10, status="going")
    db.set_rsvp_sync(ev.id, user_id=11, status="sub")
    # Switching status updates in-place instead of duplicating
    rsvps = db.set_rsvp_sync(ev.id, user_id=11, status="going")
    assert len(rsvps) == 2
    assert all(r.status == "going" for r in rsvps)

    assert db.count_player_attendance_sync(100, 11) == 1

    closed = db.set_event_status_sync(ev.id, "closed")
    assert closed is not None and closed.status == "closed"
    assert db.list_open_events_sync(100) == []


def test_match_records_and_map_stats(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    db.init_schema_sync()

    m1 = db.record_match_sync(
        guild_id=100,
        opponent="UCL",
        map_name="Mirage",
        our_score=13,
        enemy_score=8,
        recorded_by=1,
        match_type="Official",
        squad="Main",
    )
    m2 = db.record_match_sync(
        guild_id=100,
        opponent="ICL",
        map_name="Mirage",
        our_score=13,
        enemy_score=11,
        recorded_by=1,
        match_type="Scrim",
        squad="Main",
    )
    db.record_match_sync(
        guild_id=100,
        opponent="QMUL",
        map_name="Ancient",
        our_score=9,
        enemy_score=13,
        recorded_by=1,
        match_type="Scrim",
        squad="Main",
    )

    assert m1.result == "WIN"
    assert m2.result == "WIN"

    stats = db.get_match_stats_sync(100, squad="Main")
    assert stats.total_matches == 3
    assert stats.wins == 2
    assert stats.losses == 1
    assert round(stats.win_rate, 1) == 66.7
    assert stats.round_diff == (13 + 13 + 9) - (8 + 11 + 13)  # +3

    assert stats.map_stats[0].map_name == "Mirage"
    assert stats.map_stats[0].win_rate == 100.0
    assert stats.map_stats[1].map_name == "Ancient"
    assert stats.map_stats[1].win_rate == 0.0

    assert db.delete_match_sync(100, m2.id) is True
    assert len(db.list_recent_matches_sync(100)) == 2
