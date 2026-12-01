"""SQLite database repository for player profiles, events/RSVPs, and match records."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from typing import Literal

RsvpStatus = Literal["going", "sub", "absent"]


@dataclass(frozen=True)
class PlayerProfile:
    guild_id: int
    user_id: int
    ign: str
    squad: str
    role: str
    elo: int | None
    steam_url: str | None
    faceit_url: str | None
    fav_maps: str | None
    updated_at: str


@dataclass(frozen=True)
class ClubEvent:
    id: int
    guild_id: int
    channel_id: int | None
    message_id: int | None
    title: str
    event_type: str
    scheduled_time: str
    target_squad: str | None
    max_players: int
    notes: str | None
    creator_id: int
    status: str  # "open" | "closed"
    created_at: str


@dataclass(frozen=True)
class EventRsvp:
    event_id: int
    user_id: int
    status: RsvpStatus
    note: str | None
    updated_at: str


@dataclass(frozen=True)
class MatchRecord:
    id: int
    guild_id: int
    opponent: str
    map_name: str
    our_score: int
    enemy_score: int
    result: str  # "WIN" | "LOSS" | "DRAW"
    match_type: str
    squad: str
    event_name: str | None
    mvp_user_id: int | None
    recorded_by: int
    played_at: str


@dataclass(frozen=True)
class MapStatSummary:
    map_name: str
    played: int
    wins: int
    losses: int
    draws: int
    rounds_won: int
    rounds_lost: int

    @property
    def win_rate(self) -> float:
        return (self.wins / self.played * 100.0) if self.played > 0 else 0.0

    @property
    def round_diff(self) -> int:
        return self.rounds_won - self.rounds_lost


@dataclass(frozen=True)
class OverallStats:
    total_matches: int
    wins: int
    losses: int
    draws: int
    rounds_won: int
    rounds_lost: int
    map_stats: list[MapStatSummary]

    @property
    def win_rate(self) -> float:
        return (self.wins / self.total_matches * 100.0) if self.total_matches > 0 else 0.0

    @property
    def round_diff(self) -> int:
        return self.rounds_won - self.rounds_lost


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """SQLite repository with both synchronous methods and async wrappers."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def init_schema_sync(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS players (
                    guild_id    INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    ign         TEXT    NOT NULL,
                    squad       TEXT    NOT NULL DEFAULT 'Member',
                    role        TEXT    NOT NULL DEFAULT 'Flex',
                    elo         INTEGER,
                    steam_url   TEXT,
                    faceit_url  TEXT,
                    fav_maps    TEXT,
                    updated_at  TEXT    NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS events (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id        INTEGER NOT NULL,
                    channel_id      INTEGER,
                    message_id      INTEGER UNIQUE,
                    title           TEXT    NOT NULL,
                    event_type      TEXT    NOT NULL DEFAULT 'Scrim',
                    scheduled_time  TEXT    NOT NULL,
                    target_squad    TEXT,
                    max_players     INTEGER NOT NULL DEFAULT 5,
                    notes           TEXT,
                    creator_id      INTEGER NOT NULL,
                    status          TEXT    NOT NULL DEFAULT 'open',
                    created_at      TEXT    NOT NULL
                );

                CREATE TABLE IF NOT EXISTS event_rsvps (
                    event_id    INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    status      TEXT    NOT NULL CHECK (status IN ('going', 'sub', 'absent')),
                    note        TEXT,
                    updated_at  TEXT    NOT NULL,
                    PRIMARY KEY (event_id, user_id),
                    FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS matches (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id        INTEGER NOT NULL,
                    opponent        TEXT    NOT NULL,
                    map_name        TEXT    NOT NULL,
                    our_score       INTEGER NOT NULL,
                    enemy_score     INTEGER NOT NULL,
                    result          TEXT    NOT NULL CHECK (result IN ('WIN', 'LOSS', 'DRAW')),
                    match_type      TEXT    NOT NULL DEFAULT 'Scrim',
                    squad           TEXT    NOT NULL DEFAULT 'Main',
                    event_name      TEXT,
                    mvp_user_id     INTEGER,
                    recorded_by     INTEGER NOT NULL,
                    played_at       TEXT    NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_events_guild_status
                    ON events (guild_id, status);
                CREATE INDEX IF NOT EXISTS idx_matches_guild_played
                    ON matches (guild_id, played_at DESC);
                """
            )

    async def init_schema(self) -> None:
        await asyncio.to_thread(self.init_schema_sync)

    # ------------------------------------------------------------------
    # Players / Roster
    # ------------------------------------------------------------------

    def upsert_player_sync(
        self,
        *,
        guild_id: int,
        user_id: int,
        ign: str,
        squad: str = "Member",
        role: str = "Flex",
        elo: int | None = None,
        steam_url: str | None = None,
        faceit_url: str | None = None,
        fav_maps: str | None = None,
    ) -> PlayerProfile:
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO players (
                    guild_id, user_id, ign, squad, role, elo,
                    steam_url, faceit_url, fav_maps, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET
                    ign        = excluded.ign,
                    squad      = excluded.squad,
                    role       = excluded.role,
                    elo        = COALESCE(excluded.elo, players.elo),
                    steam_url  = COALESCE(excluded.steam_url, players.steam_url),
                    faceit_url = COALESCE(excluded.faceit_url, players.faceit_url),
                    fav_maps   = COALESCE(excluded.fav_maps, players.fav_maps),
                    updated_at = excluded.updated_at;
                """,
                (
                    guild_id,
                    user_id,
                    ign.strip(),
                    squad,
                    role,
                    elo,
                    steam_url.strip() if steam_url else None,
                    faceit_url.strip() if faceit_url else None,
                    fav_maps.strip() if fav_maps else None,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM players WHERE guild_id = ? AND user_id = ?;",
                (guild_id, user_id),
            ).fetchone()
        assert row is not None
        return self._row_to_player(row)

    async def upsert_player(self, **kwargs) -> PlayerProfile:
        return await asyncio.to_thread(self.upsert_player_sync, **kwargs)

    def get_player_sync(self, guild_id: int, user_id: int) -> PlayerProfile | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM players WHERE guild_id = ? AND user_id = ?;",
                (guild_id, user_id),
            ).fetchone()
        return self._row_to_player(row) if row else None

    async def get_player(self, guild_id: int, user_id: int) -> PlayerProfile | None:
        return await asyncio.to_thread(self.get_player_sync, guild_id, user_id)

    def list_players_sync(
        self, guild_id: int, squad: str | None = None
    ) -> list[PlayerProfile]:
        with self._connect() as conn:
            if squad:
                rows = conn.execute(
                    "SELECT * FROM players WHERE guild_id = ? AND squad = ? ORDER BY COALESCE(elo, 0) DESC, ign ASC;",
                    (guild_id, squad),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM players WHERE guild_id = ? ORDER BY COALESCE(elo, 0) DESC, ign ASC;",
                    (guild_id,),
                ).fetchall()
        return [self._row_to_player(r) for r in rows]

    async def list_players(
        self, guild_id: int, squad: str | None = None
    ) -> list[PlayerProfile]:
        return await asyncio.to_thread(self.list_players_sync, guild_id, squad)

    def remove_player_sync(self, guild_id: int, user_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM players WHERE guild_id = ? AND user_id = ?;",
                (guild_id, user_id),
            )
            return cur.rowcount > 0

    async def remove_player(self, guild_id: int, user_id: int) -> bool:
        return await asyncio.to_thread(self.remove_player_sync, guild_id, user_id)

    # ------------------------------------------------------------------
    # Events & RSVPs
    # ------------------------------------------------------------------

    def create_event_sync(
        self,
        *,
        guild_id: int,
        title: str,
        event_type: str,
        scheduled_time: str,
        creator_id: int,
        max_players: int = 5,
        target_squad: str | None = None,
        notes: str | None = None,
    ) -> ClubEvent:
        now = _utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO events (
                    guild_id, title, event_type, scheduled_time,
                    target_squad, max_players, notes, creator_id, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?);
                """,
                (
                    guild_id,
                    title.strip(),
                    event_type,
                    scheduled_time.strip(),
                    target_squad,
                    max_players,
                    notes.strip() if notes else None,
                    creator_id,
                    now,
                ),
            )
            event_id = cur.lastrowid
            row = conn.execute("SELECT * FROM events WHERE id = ?;", (event_id,)).fetchone()
        assert row is not None
        return self._row_to_event(row)

    async def create_event(self, **kwargs) -> ClubEvent:
        return await asyncio.to_thread(self.create_event_sync, **kwargs)

    def attach_event_message_sync(
        self, event_id: int, channel_id: int, message_id: int
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE events SET channel_id = ?, message_id = ? WHERE id = ?;",
                (channel_id, message_id, event_id),
            )

    async def attach_event_message(
        self, event_id: int, channel_id: int, message_id: int
    ) -> None:
        await asyncio.to_thread(
            self.attach_event_message_sync, event_id, channel_id, message_id
        )

    def get_event_by_id_sync(self, event_id: int) -> ClubEvent | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM events WHERE id = ?;", (event_id,)).fetchone()
        return self._row_to_event(row) if row else None

    async def get_event_by_id(self, event_id: int) -> ClubEvent | None:
        return await asyncio.to_thread(self.get_event_by_id_sync, event_id)

    def get_event_by_message_sync(self, message_id: int) -> ClubEvent | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM events WHERE message_id = ?;", (message_id,)
            ).fetchone()
        return self._row_to_event(row) if row else None

    async def get_event_by_message(self, message_id: int) -> ClubEvent | None:
        return await asyncio.to_thread(self.get_event_by_message_sync, message_id)

    def list_open_events_sync(self, guild_id: int, limit: int = 10) -> list[ClubEvent]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM events
                WHERE guild_id = ? AND status = 'open'
                ORDER BY id DESC
                LIMIT ?;
                """,
                (guild_id, limit),
            ).fetchall()
        return [self._row_to_event(r) for r in rows]

    async def list_open_events(self, guild_id: int, limit: int = 10) -> list[ClubEvent]:
        return await asyncio.to_thread(self.list_open_events_sync, guild_id, limit)

    def set_event_status_sync(self, event_id: int, status: str) -> ClubEvent | None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE events SET status = ? WHERE id = ?;", (status, event_id)
            )
            row = conn.execute("SELECT * FROM events WHERE id = ?;", (event_id,)).fetchone()
        return self._row_to_event(row) if row else None

    async def set_event_status(self, event_id: int, status: str) -> ClubEvent | None:
        return await asyncio.to_thread(self.set_event_status_sync, event_id, status)

    def set_rsvp_sync(
        self,
        event_id: int,
        user_id: int,
        status: RsvpStatus,
        note: str | None = None,
    ) -> list[EventRsvp]:
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO event_rsvps (event_id, user_id, status, note, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(event_id, user_id) DO UPDATE SET
                    status     = excluded.status,
                    note       = excluded.note,
                    updated_at = excluded.updated_at;
                """,
                (event_id, user_id, status, note, now),
            )
            rows = conn.execute(
                "SELECT * FROM event_rsvps WHERE event_id = ? ORDER BY updated_at ASC;",
                (event_id,),
            ).fetchall()
        return [self._row_to_rsvp(r) for r in rows]

    async def set_rsvp(
        self,
        event_id: int,
        user_id: int,
        status: RsvpStatus,
        note: str | None = None,
    ) -> list[EventRsvp]:
        return await asyncio.to_thread(
            self.set_rsvp_sync, event_id, user_id, status, note
        )

    def get_rsvps_sync(self, event_id: int) -> list[EventRsvp]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM event_rsvps WHERE event_id = ? ORDER BY updated_at ASC;",
                (event_id,),
            ).fetchall()
        return [self._row_to_rsvp(r) for r in rows]

    async def get_rsvps(self, event_id: int) -> list[EventRsvp]:
        return await asyncio.to_thread(self.get_rsvps_sync, event_id)

    def count_player_attendance_sync(self, guild_id: int, user_id: int) -> int:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM event_rsvps r
                JOIN events e ON e.id = r.event_id
                WHERE e.guild_id = ? AND r.user_id = ? AND r.status = 'going';
                """,
                (guild_id, user_id),
            ).fetchone()
        return int(row["cnt"]) if row else 0

    async def count_player_attendance(self, guild_id: int, user_id: int) -> int:
        return await asyncio.to_thread(
            self.count_player_attendance_sync, guild_id, user_id
        )

    # ------------------------------------------------------------------
    # Match Records & Stats
    # ------------------------------------------------------------------

    def record_match_sync(
        self,
        *,
        guild_id: int,
        opponent: str,
        map_name: str,
        our_score: int,
        enemy_score: int,
        recorded_by: int,
        match_type: str = "Scrim",
        squad: str = "Main",
        event_name: str | None = None,
        mvp_user_id: int | None = None,
    ) -> MatchRecord:
        if our_score > enemy_score:
            result = "WIN"
        elif our_score < enemy_score:
            result = "LOSS"
        else:
            result = "DRAW"

        now = _utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO matches (
                    guild_id, opponent, map_name, our_score, enemy_score,
                    result, match_type, squad, event_name, mvp_user_id,
                    recorded_by, played_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    guild_id,
                    opponent.strip(),
                    map_name,
                    our_score,
                    enemy_score,
                    result,
                    match_type,
                    squad,
                    event_name.strip() if event_name else None,
                    mvp_user_id,
                    recorded_by,
                    now,
                ),
            )
            match_id = cur.lastrowid
            row = conn.execute("SELECT * FROM matches WHERE id = ?;", (match_id,)).fetchone()
        assert row is not None
        return self._row_to_match(row)

    async def record_match(self, **kwargs) -> MatchRecord:
        return await asyncio.to_thread(self.record_match_sync, **kwargs)

    def list_recent_matches_sync(
        self,
        guild_id: int,
        *,
        limit: int = 10,
        squad: str | None = None,
        match_type: str | None = None,
    ) -> list[MatchRecord]:
        clauses = ["guild_id = ?"]
        params: list[object] = [guild_id]
        if squad:
            clauses.append("squad = ?")
            params.append(squad)
        if match_type:
            clauses.append("match_type = ?")
            params.append(match_type)
        params.append(limit)
        sql = f"""
            SELECT * FROM matches
            WHERE {' AND '.join(clauses)}
            ORDER BY id DESC
            LIMIT ?;
        """
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_match(r) for r in rows]

    async def list_recent_matches(self, guild_id: int, **kwargs) -> list[MatchRecord]:
        return await asyncio.to_thread(
            lambda: self.list_recent_matches_sync(guild_id, **kwargs)
        )

    def delete_match_sync(self, guild_id: int, match_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM matches WHERE guild_id = ? AND id = ?;",
                (guild_id, match_id),
            )
            return cur.rowcount > 0

    async def delete_match(self, guild_id: int, match_id: int) -> bool:
        return await asyncio.to_thread(self.delete_match_sync, guild_id, match_id)

    def get_match_stats_sync(
        self,
        guild_id: int,
        *,
        squad: str | None = None,
        match_type: str | None = None,
        days: int | None = None,
    ) -> OverallStats:
        clauses = ["guild_id = ?"]
        params: list[object] = [guild_id]
        if squad:
            clauses.append("squad = ?")
            params.append(squad)
        if match_type:
            clauses.append("match_type = ?")
            params.append(match_type)
        if days is not None and days > 0:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            clauses.append("played_at >= ?")
            params.append(cutoff)

        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    map_name,
                    COUNT(*) AS played,
                    SUM(CASE WHEN result = 'WIN' THEN 1 ELSE 0 END) AS wins,
                    SUM(CASE WHEN result = 'LOSS' THEN 1 ELSE 0 END) AS losses,
                    SUM(CASE WHEN result = 'DRAW' THEN 1 ELSE 0 END) AS draws,
                    SUM(our_score) AS rounds_won,
                    SUM(enemy_score) AS rounds_lost
                FROM matches
                WHERE {where_sql}
                GROUP BY map_name
                ORDER BY played DESC, wins DESC, map_name ASC;
                """,
                params,
            ).fetchall()

        map_stats = [
            MapStatSummary(
                map_name=r["map_name"],
                played=int(r["played"]),
                wins=int(r["wins"]),
                losses=int(r["losses"]),
                draws=int(r["draws"]),
                rounds_won=int(r["rounds_won"]),
                rounds_lost=int(r["rounds_lost"]),
            )
            for r in rows
        ]
        # Sort by win_rate descending, then games played descending
        map_stats.sort(key=lambda m: (m.win_rate, m.played, m.round_diff), reverse=True)

        return OverallStats(
            total_matches=sum(m.played for m in map_stats),
            wins=sum(m.wins for m in map_stats),
            losses=sum(m.losses for m in map_stats),
            draws=sum(m.draws for m in map_stats),
            rounds_won=sum(m.rounds_won for m in map_stats),
            rounds_lost=sum(m.rounds_lost for m in map_stats),
            map_stats=map_stats,
        )

    async def get_match_stats(self, guild_id: int, **kwargs) -> OverallStats:
        return await asyncio.to_thread(
            lambda: self.get_match_stats_sync(guild_id, **kwargs)
        )

    # ------------------------------------------------------------------
    # Row converters
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_player(row: sqlite3.Row) -> PlayerProfile:
        return PlayerProfile(
            guild_id=int(row["guild_id"]),
            user_id=int(row["user_id"]),
            ign=str(row["ign"]),
            squad=str(row["squad"]),
            role=str(row["role"]),
            elo=int(row["elo"]) if row["elo"] is not None else None,
            steam_url=row["steam_url"],
            faceit_url=row["faceit_url"],
            fav_maps=row["fav_maps"],
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> ClubEvent:
        return ClubEvent(
            id=int(row["id"]),
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]) if row["channel_id"] is not None else None,
            message_id=int(row["message_id"]) if row["message_id"] is not None else None,
            title=str(row["title"]),
            event_type=str(row["event_type"]),
            scheduled_time=str(row["scheduled_time"]),
            target_squad=row["target_squad"],
            max_players=int(row["max_players"]),
            notes=row["notes"],
            creator_id=int(row["creator_id"]),
            status=str(row["status"]),
            created_at=str(row["created_at"]),
        )

    @staticmethod
    def _row_to_rsvp(row: sqlite3.Row) -> EventRsvp:
        return EventRsvp(
            event_id=int(row["event_id"]),
            user_id=int(row["user_id"]),
            status=row["status"],
            note=row["note"],
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _row_to_match(row: sqlite3.Row) -> MatchRecord:
        return MatchRecord(
            id=int(row["id"]),
            guild_id=int(row["guild_id"]),
            opponent=str(row["opponent"]),
            map_name=str(row["map_name"]),
            our_score=int(row["our_score"]),
            enemy_score=int(row["enemy_score"]),
            result=str(row["result"]),
            match_type=str(row["match_type"]),
            squad=str(row["squad"]),
            event_name=row["event_name"],
            mvp_user_id=int(row["mvp_user_id"]) if row["mvp_user_id"] is not None else None,
            recorded_by=int(row["recorded_by"]),
            played_at=str(row["played_at"]),
        )
