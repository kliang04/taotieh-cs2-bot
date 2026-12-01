"""Unit tests for 5v5 team balancer (Elo + CS2 role balancing)."""

from __future__ import annotations

import random
import pytest

from taotieh_bot.services.team_balancer import LobbyPlayer, split_teams


def test_balanced_split_separates_specialists_and_balances_elo() -> None:
    players = [
        LobbyPlayer(1, "IGL_High", role="IGL", elo=2400),
        LobbyPlayer(2, "IGL_Mid", role="IGL", elo=2000),
        LobbyPlayer(3, "AWP_High", role="AWPer", elo=2500),
        LobbyPlayer(4, "AWP_Mid", role="AWPer", elo=2100),
        LobbyPlayer(5, "Entry1", role="Entry", elo=2200),
        LobbyPlayer(6, "Entry2", role="Entry", elo=2150),
        LobbyPlayer(7, "Lurk1", role="Lurker", elo=1950),
        LobbyPlayer(8, "Lurk2", role="Lurker", elo=1900),
        LobbyPlayer(9, "Sup1", role="Support", elo=1850),
        LobbyPlayer(10, "Sup2", role="Support", elo=1800),
        LobbyPlayer(11, "ExtraSub", role="Flex", elo=1700),
    ]

    res = split_teams(players, mode="balanced", max_active=10, rng=random.Random(42))
    assert len(res.team_a) == 5
    assert len(res.team_b) == 5
    assert [p.user_id for p in res.bench] == [11]

    # Each team should have 1 AWPer and 1 IGL instead of stacking both on one side
    assert sum(1 for p in res.team_a if p.role == "AWPer") == 1
    assert sum(1 for p in res.team_b if p.role == "AWPer") == 1
    assert sum(1 for p in res.team_a if p.role == "IGL") == 1
    assert sum(1 for p in res.team_b if p.role == "IGL") == 1

    # Average Elo difference should be very tight
    assert res.elo_diff <= 30.0

    # Captains should be the IGLs on each team
    assert res.captain_a.role == "IGL"
    assert res.captain_b.role == "IGL"


def test_random_split_and_minimum_players() -> None:
    with pytest.raises(ValueError):
        split_teams([LobbyPlayer(1, "Solo")])

    players = [LobbyPlayer(i, f"P{i}") for i in range(1, 7)]
    res = split_teams(players, mode="random", rng=random.Random(7))
    assert len(res.team_a) == 3
    assert len(res.team_b) == 3
    assert len(res.bench) == 0
