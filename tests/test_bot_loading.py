"""Smoke test ensuring all Discord Cogs, slash command groups, and views instantiate cleanly."""

from __future__ import annotations

import importlib
from pathlib import Path

from taotieh_bot.bot import COGS, TaotiehBot
from taotieh_bot.cogs.events import EventsCog
from taotieh_bot.cogs.inhouse import InhouseCog
from taotieh_bot.cogs.matches import MatchesCog
from taotieh_bot.cogs.roster import RosterCog
from taotieh_bot.config import Settings


def test_bot_and_all_slash_command_trees_register(tmp_path: Path) -> None:
    settings = Settings(
        discord_token="dummy_token_for_unit_test",
        guild_id=None,
        club_name="Taotieh Test Club",
        database_path=tmp_path / "bot_smoke.db",
    )
    bot = TaotiehBot(settings)
    bot.db.init_schema_sync()

    # Verify every configured extension module imports cleanly and exposes async setup()
    for ext in COGS:
        mod = importlib.import_module(ext)
        assert callable(getattr(mod, "setup", None))

    # Instantiate Cogs and verify their slash command groups & subcommands
    for cog_cls in (RosterCog, EventsCog, InhouseCog, MatchesCog):
        cog = cog_cls(bot)
        for cmd in cog.get_app_commands():
            bot.tree.add_command(cmd)

    bot._register_utility_commands()

    cmd_map = {cmd.name: cmd for cmd in bot.tree.get_commands()}
    assert {"profile", "roster", "event", "inhouse", "veto", "match", "help"} <= set(
        cmd_map.keys()
    )

    # Verify subcommands exist on each group
    profile_subs = {c.name for c in cmd_map["profile"].commands}  # type: ignore[attr-defined]
    assert {"set", "admin_set", "view", "remove"} <= profile_subs

    event_subs = {c.name for c in cmd_map["event"].commands}  # type: ignore[attr-defined]
    assert {"create", "list", "ping_missing", "close"} <= event_subs

    inhouse_subs = {c.name for c in cmd_map["inhouse"].commands}  # type: ignore[attr-defined]
    assert {"lobby", "voice_split"} <= inhouse_subs

    match_subs = {c.name for c in cmd_map["match"].commands}  # type: ignore[attr-defined]
    assert {"record", "recent", "stats", "delete"} <= match_subs
