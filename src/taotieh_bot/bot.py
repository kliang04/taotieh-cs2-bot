"""Main Discord Bot client, persistent view registration, and command tree sync."""

from __future__ import annotations

import logging
import discord
from discord.ext import commands

from taotieh_bot.config import Settings
from taotieh_bot.constants import COLOR_BRAND
from taotieh_bot.database import Database
from taotieh_bot.views.event_view import EventRsvpView

logger = logging.getLogger("taotieh_bot")

COGS: tuple[str, ...] = (
    "taotieh_bot.cogs.roster",
    "taotieh_bot.cogs.events",
    "taotieh_bot.cogs.inhouse",
    "taotieh_bot.cogs.matches",
)


class TaotiehBot(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.voice_states = True

        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
        )
        self.settings = settings
        self.db = Database(settings.database_path)
        self._initial_sync_done = False

    async def setup_hook(self) -> None:
        await self.db.init_schema()
        logger.info("SQLite database initialized at %s", self.settings.database_path)

        # Register persistent RSVP view so buttons keep working across restarts
        self.add_view(EventRsvpView())

        for ext in COGS:
            await self.load_extension(ext)
            logger.info("Loaded extension: %s", ext)

        self._register_utility_commands()

        if self.settings.guild_id:
            await self._sync_to_guild(discord.Object(id=self.settings.guild_id))

    async def _sync_to_guild(self, guild: discord.abc.Snowflake) -> None:
        try:
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            logger.info(
                "Synced %d slash commands instantaneously to guild %s",
                len(synced),
                guild.id,
            )
        except discord.HTTPException as exc:
            logger.warning("Failed to sync commands to guild %s: %s", guild.id, exc)

    def _register_utility_commands(self) -> None:
        @self.tree.command(name="help", description="查看饕餮 CS2 俱乐部管理 Bot 的全部指令指南")
        async def help_cmd(interaction: discord.Interaction) -> None:
            embed = discord.Embed(
                title=f"📖 {self.settings.club_name} · 管理助手使用指南",
                description="专为 CS2 俱乐部打造的战队日常管理、约训点名、内战分队与战绩统计工具。",
                color=COLOR_BRAND,
            )
            embed.add_field(
                name="🪪 队员档案与花名册",
                value=(
                    "`/profile set` — 绑定游戏 ID、主打位置、Elo、Steam/Faceit\n"
                    "`/profile view` — 查看选手卡片与累计出勤\n"
                    "`/profile admin_set` — [管理] 调整队员分组（一队/青训/替补）\n"
                    "`/roster` — 查看俱乐部完整战队大名单"
                ),
                inline=False,
            )
            embed.add_field(
                name="📅 约训 / 比赛报名面板",
                value=(
                    "`/event create` — 发布带【参加/替补/请假】持久化按钮的报名卡\n"
                    "`/event list` — 查看进行中的报名面板\n"
                    "`/event ping_missing` — 一键 @提醒尚未表态的阵容队员\n"
                    "`/event close` — 截止指定活动报名"
                ),
                inline=False,
            )
            embed.add_field(
                name="🎲 5v5 内战分队 & 地图 BP",
                value=(
                    "`/inhouse lobby` — 开启 10 人内战车队（支持 Elo+位置均衡分队 & 随机分队）\n"
                    "`/inhouse voice_split` — 一键把当前语音频道成员分成两队\n"
                    "`/veto` — 独立启动 CS2 现役 7 图 BO1 / BO3 选图选边面板"
                ),
                inline=False,
            )
            embed.add_field(
                name="📊 训练赛 / 正式赛战报统计",
                value=(
                    "`/match record` — 登记比赛单图比分与关键先生\n"
                    "`/match recent` — 浏览近期战报列表\n"
                    "`/match stats` — 查看总胜率、净胜回合与各张地图胜率条形图"
                ),
                inline=False,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

    async def on_ready(self) -> None:
        assert self.user is not None
        logger.info("Logged in as %s (ID: %d)", self.user, self.user.id)

        # Auto-sync instantaneously to all joined servers when DISCORD_GUILD_ID is unset
        if not self._initial_sync_done:
            self._initial_sync_done = True
            if self.settings.guild_id is None:
                for guild in self.guilds:
                    await self._sync_to_guild(guild)

        await self.change_presence(
            activity=discord.Game(name="Counter-Strike 2 · /help")
        )

    async def on_guild_join(self, guild: discord.Guild) -> None:
        logger.info("Joined guild: %s (ID: %d)", guild.name, guild.id)
        if self.settings.guild_id is None or self.settings.guild_id == guild.id:
            await self._sync_to_guild(guild)
