"""Environment configuration loader."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    discord_token: str
    guild_id: int | None
    club_name: str
    database_path: Path

    @classmethod
    def from_env(cls, env_file: str | Path | None = None) -> Settings:
        load_dotenv(dotenv_path=env_file)

        token = os.getenv("DISCORD_TOKEN", "").strip()
        raw_guild = os.getenv("DISCORD_GUILD_ID", "").strip()
        guild_id: int | None = None
        if raw_guild:
            try:
                guild_id = int(raw_guild)
            except ValueError as exc:
                raise ValueError(
                    f"DISCORD_GUILD_ID 必须是纯数字服务器 ID，当前值: {raw_guild!r}"
                ) from exc

        club_name = os.getenv("CLUB_NAME", "Taotieh Gaming 饕餮俱乐部").strip() or "Taotieh Gaming 饕餮俱乐部"
        db_path = Path(os.getenv("DATABASE_PATH", "data/taotieh.db").strip() or "data/taotieh.db")

        return cls(
            discord_token=token,
            guild_id=guild_id,
            club_name=club_name,
            database_path=db_path,
        )
