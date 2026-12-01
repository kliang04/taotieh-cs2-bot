"""5v5 in-house team splitter with Elo + CS2 role balancing."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
import random
from typing import Literal

SplitMode = Literal["balanced", "random"]
DEFAULT_FALLBACK_ELO = 1500


@dataclass(frozen=True)
class LobbyPlayer:
    user_id: int
    display_name: str
    role: str = "Flex"
    elo: int | None = None

    @property
    def mention(self) -> str:
        return f"<@{self.user_id}>"


@dataclass(frozen=True)
class TeamSplitResult:
    team_a: list[LobbyPlayer]
    team_b: list[LobbyPlayer]
    bench: list[LobbyPlayer]
    captain_a: LobbyPlayer
    captain_b: LobbyPlayer
    avg_elo_a: float
    avg_elo_b: float
    mode: SplitMode

    @property
    def elo_diff(self) -> float:
        return abs(self.avg_elo_a - self.avg_elo_b)


def _effective_elo_map(players: list[LobbyPlayer]) -> dict[int, float]:
    known = [p.elo for p in players if p.elo is not None]
    baseline = sum(known) / len(known) if known else float(DEFAULT_FALLBACK_ELO)
    return {
        p.user_id: float(p.elo) if p.elo is not None else baseline
        for p in players
    }


def _pick_captain(team: list[LobbyPlayer], elo_map: dict[int, float]) -> LobbyPlayer:
    """Prefer an IGL first, then highest effective Elo."""
    igls = [p for p in team if p.role == "IGL"]
    pool = igls if igls else team
    return max(pool, key=lambda p: elo_map[p.user_id])


def _role_imbalance_penalty(
    team_a: tuple[LobbyPlayer, ...], team_b: tuple[LobbyPlayer, ...]
) -> float:
    """Penalize stacking scarce specialist roles (IGL, AWPer) on one team."""
    counts_a = Counter(p.role for p in team_a)
    counts_b = Counter(p.role for p in team_b)

    penalty = 0.0
    for key_role, weight in (
        ("AWPer", 160.0),
        ("IGL", 140.0),
        ("Entry", 50.0),
        ("Lurker", 40.0),
        ("Support", 40.0),
    ):
        diff = abs(counts_a[key_role] - counts_b[key_role])
        if diff > 1:
            penalty += (diff - 1) * weight
    return penalty


def split_teams(
    players: list[LobbyPlayer],
    *,
    mode: SplitMode = "balanced",
    max_active: int = 10,
    rng: random.Random | None = None,
) -> TeamSplitResult:
    """Split a list of players (at least 2) into Team A and Team B.

    If more than `max_active` players are present, the first `max_active` enter the match
    and the rest are placed on the bench in signup order.
    """
    if len(players) < 2:
        raise ValueError("至少需要 2 名玩家才能进行分队。")

    rand = rng or random.Random()
    active = list(players[:max_active])
    bench = list(players[max_active:])

    # If active count is odd, move the last queued player to bench when >= 3 players?
    # Keep uneven split (e.g. 3v2) allowed for casual testing unless > max_active.
    elo_map = _effective_elo_map(active)
    half = len(active) // 2

    if mode == "random":
        shuffled = list(active)
        rand.shuffle(shuffled)
        team_a = shuffled[: len(shuffled) - half]
        team_b = shuffled[len(shuffled) - half :]
    else:
        shuffled = list(active)
        rand.shuffle(shuffled)  # Randomize order so ties yield fresh splits
        size_a = len(shuffled) - half

        if len(shuffled) <= 12:
            best_cost = float("inf")
            best_pairs: list[tuple[list[LobbyPlayer], list[LobbyPlayer]]] = []

            # Fix element 0 in Team A when sizes are equal to halve symmetric checks
            anchor_symmetric = size_a == half
            indices = range(len(shuffled))
            combo_iter = (
                ((0,) + rest for rest in combinations(range(1, len(shuffled)), size_a - 1))
                if anchor_symmetric
                else combinations(indices, size_a)
            )

            for idx_a in combo_iter:
                set_a = set(idx_a)
                tup_a = tuple(shuffled[i] for i in idx_a)
                tup_b = tuple(shuffled[i] for i in indices if i not in set_a)

                avg_a = sum(elo_map[p.user_id] for p in tup_a) / len(tup_a)
                avg_b = sum(elo_map[p.user_id] for p in tup_b) / len(tup_b)
                cost = abs(avg_a - avg_b) + _role_imbalance_penalty(tup_a, tup_b)

                if cost < best_cost - 1e-6:
                    best_cost = cost
                    best_pairs = [(list(tup_a), list(tup_b))]
                elif abs(cost - best_cost) <= 1e-6:
                    best_pairs.append((list(tup_a), list(tup_b)))

            team_a, team_b = rand.choice(best_pairs)
            if rand.random() < 0.5 and len(team_a) == len(team_b):
                team_a, team_b = team_b, team_a
        else:
            # Snake draft fallback for large custom lobbies (>12 active)
            ordered = sorted(shuffled, key=lambda p: elo_map[p.user_id], reverse=True)
            team_a, team_b = [], []
            for idx, player in enumerate(ordered):
                block = idx // 2
                if (idx % 2 == 0 and block % 2 == 0) or (idx % 2 == 1 and block % 2 == 1):
                    team_a.append(player)
                else:
                    team_b.append(player)

    avg_elo_a = sum(elo_map[p.user_id] for p in team_a) / len(team_a)
    avg_elo_b = sum(elo_map[p.user_id] for p in team_b) / len(team_b)

    return TeamSplitResult(
        team_a=team_a,
        team_b=team_b,
        bench=bench,
        captain_a=_pick_captain(team_a, elo_map),
        captain_b=_pick_captain(team_b, elo_map),
        avg_elo_a=round(avg_elo_a, 1),
        avg_elo_b=round(avg_elo_b, 1),
        mode=mode,
    )
