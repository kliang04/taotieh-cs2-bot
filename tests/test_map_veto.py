"""Unit tests for CS2 BO1 and BO3 Map Veto state machine."""

from __future__ import annotations

import pytest
from taotieh_bot.services.map_veto import MapVetoSession


def test_bo1_full_veto_sequence() -> None:
    session = MapVetoSession(
        captain_a_id=101,
        captain_b_id=202,
        team_a_name="Taotieh Main",
        team_b_name="Taotieh Academy",
        series_format="BO1",
    )
    assert session.active_captain_id == 101

    bans = ["Nuke", "Train", "Anubis", "Vertigo"]
    # Vertigo is not in ACTIVE_DUTY_MAPS -> should raise
    with pytest.raises(ValueError):
        session.choose_map("Vertigo")

    valid_bans = ["Nuke", "Train", "Anubis", "Inferno", "Dust2", "Ancient"]
    for idx, m in enumerate(valid_bans):
        expected_cap = 101 if idx % 2 == 0 else 202
        assert session.active_captain_id == expected_cap
        session.choose_map(m)

    # Only Mirage remains -> auto-promoted to Decider, waiting on Team A side choice
    assert not session.is_finished
    assert len(session.picked_maps) == 1
    assert session.picked_maps[0].map_name == "Mirage"
    assert session.picked_maps[0].picked_by == "DECIDER"
    assert session.active_captain_id == 101

    with pytest.raises(ValueError):
        session.choose_map("Mirage")  # Must pick side now, not map

    session.choose_side("CT")
    assert session.is_finished
    assert session.picked_maps[0].chosen_side == "CT"
    assert session.picked_maps[0].side_chooser == "A"


def test_bo3_full_veto_sequence() -> None:
    session = MapVetoSession(
        captain_a_id=101,
        captain_b_id=202,
        team_a_name="KCL Taotieh",
        team_b_name="UCL",
        series_format="BO3",
    )

    # 1. A bans Nuke, 2. B bans Train
    session.choose_map("Nuke", actor_team="A")
    session.choose_map("Train", actor_team="B")

    # 3. A picks Mirage -> 4. B chooses CT
    session.choose_map("Mirage", actor_team="A")
    session.choose_side("CT", actor_team="B")

    # 5. B picks Ancient -> 6. A chooses T
    session.choose_map("Ancient", actor_team="B")
    session.choose_side("T", actor_team="A")

    # 7. A bans Anubis -> 8. B bans Inferno -> Dust2 becomes Map 3 Decider!
    session.choose_map("Anubis", actor_team="A")
    session.choose_map("Inferno", actor_team="B")

    assert session.is_finished
    assert [m.map_name for m in session.picked_maps] == ["Mirage", "Ancient", "Dust2"]
    assert session.picked_maps[0].picked_by == "A"
    assert session.picked_maps[0].chosen_side == "CT"
    assert session.picked_maps[1].picked_by == "B"
    assert session.picked_maps[1].chosen_side == "T"
    assert session.picked_maps[2].picked_by == "DECIDER"
    assert session.picked_maps[2].chosen_side is None  # Knife round in BO3
