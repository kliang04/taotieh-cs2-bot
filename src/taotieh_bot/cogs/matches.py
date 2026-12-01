"""Scrim & official match result logging and map win-rate statistics."""

from __future__ import annotations

from typing import TYPE_CHECKING
import discord
from discord import app_commands
from discord.ext import commands

from taotieh_bot.constants import (
    ALL_CS2_MAPS,
    COLOR_BRAND,
    COLOR_DANGER,
    COLOR_SUCCESS,
    COLOR_WARNING,
    MAP_EMOJI,
    MATCH_TYPES,
    SQUAD_TIERS,
)

if TYPE_CHECKING:
    from taotieh_bot.bot import TaotiehBot

MAP_CHOICES = [
    app_commands.Choice(name=f"{MAP_EMOJI.get(m, '🗺️')} {m}", value=m)
    for m in ALL_CS2_MAPS
]
MATCH_TYPE_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in MATCH_TYPES.items()
]
MATCH_SQUAD_CHOICES = [
    app_commands.Choice(name="🏆 一队 (Main)", value="Main"),
    app_commands.Choice(name="🌱 青训/二队 (Academy)", value="Academy"),
    app_commands.Choice(name="🔀 混合阵容 (Mix)", value="Mix"),
]


def _progress_bar(pct: float, width: int = 10) -> str:
    filled = round(max(0.0, min(100.0, pct)) / 100.0 * width)
    return "█" * filled + "░" * (width - filled)


class MatchesCog(commands.Cog):
    """训练赛与正式比赛战报记录及地图胜率统计模块。"""

    match_group = app_commands.Group(
        name="match",
        description="登记训练赛/正式赛战报并统计战队各张地图胜率",
        guild_only=True,
    )

    def __init__(self, bot: TaotiehBot) -> None:
        self.bot = bot

    @match_group.command(name="record", description="登记一场 CS2 单图比分战报")
    @app_commands.describe(
        opponent="对手战队名称（如 UCL Esports / Imperial）",
        map_name="比赛地图",
        our_score="我方得分（如 13）",
        enemy_score="对方得分（如 9）",
        match_type="比赛性质（默认训练赛 Scrim）",
        squad="出战阵容（默认一队 Main）",
        event_name="所属赛事或场次备注（如 London Showdown BO3 图1）",
        mvp="本场发挥亮眼队员（可选）",
    )
    @app_commands.choices(
        map_name=MAP_CHOICES,
        match_type=MATCH_TYPE_CHOICES,
        squad=MATCH_SQUAD_CHOICES,
    )
    async def match_record(
        self,
        interaction: discord.Interaction,
        opponent: str,
        map_name: app_commands.Choice[str],
        our_score: app_commands.Range[int, 0, 60],
        enemy_score: app_commands.Range[int, 0, 60],
        match_type: app_commands.Choice[str] | None = None,
        squad: app_commands.Choice[str] | None = None,
        event_name: str | None = None,
        mvp: discord.Member | None = None,
    ) -> None:
        assert interaction.guild_id is not None

        mtype = match_type.value if match_type else "Scrim"
        sq = squad.value if squad else "Main"

        rec = await self.bot.db.record_match(
            guild_id=interaction.guild_id,
            opponent=opponent,
            map_name=map_name.value,
            our_score=our_score,
            enemy_score=enemy_score,
            recorded_by=interaction.user.id,
            match_type=mtype,
            squad=sq,
            event_name=event_name,
            mvp_user_id=mvp.id if mvp else None,
        )

        if rec.result == "WIN":
            badge, color = "🏆 胜利 (WIN)", COLOR_SUCCESS
        elif rec.result == "LOSS":
            badge, color = "❌ 失利 (LOSS)", COLOR_DANGER
        else:
            badge, color = "🤝 平局 (DRAW)", COLOR_WARNING

        diff = rec.our_score - rec.enemy_score
        diff_str = f"+{diff}" if diff > 0 else str(diff)
        map_icon = MAP_EMOJI.get(rec.map_name, "🗺️")

        embed = discord.Embed(
            title=f"{badge} · {self.bot.settings.club_name} `{rec.our_score} : {rec.enemy_score}` {rec.opponent}",
            color=color,
        )
        embed.add_field(name="🗺️ 地图", value=f"{map_icon} **{rec.map_name}**", inline=True)
        embed.add_field(
            name="🏷️ 类型 / 阵容",
            value=f"{MATCH_TYPES.get(rec.match_type, rec.match_type)} · {SQUAD_TIERS.get(rec.squad, rec.squad)}",
            inline=True,
        )
        embed.add_field(name="📊 净胜回合", value=f"`{diff_str}`", inline=True)

        if rec.event_name:
            embed.add_field(name="🏅 赛事备注", value=rec.event_name, inline=True)
        if rec.mvp_user_id:
            embed.add_field(name="⭐ 本场关键先生", value=f"<@{rec.mvp_user_id}>", inline=True)

        embed.set_footer(text=f"战报 ID: #{rec.id} · 记录人: {interaction.user.display_name}")
        await interaction.response.send_message(embed=embed)

    @match_group.command(name="recent", description="查看最近的训练赛与比赛战报列表")
    @app_commands.describe(
        limit="显示场次数（默认 10 场）",
        squad="按出战阵容筛选（可选）",
        match_type="按比赛性质筛选（可选）",
    )
    @app_commands.choices(squad=MATCH_SQUAD_CHOICES, match_type=MATCH_TYPE_CHOICES)
    async def match_recent(
        self,
        interaction: discord.Interaction,
        limit: app_commands.Range[int, 1, 25] = 10,
        squad: app_commands.Choice[str] | None = None,
        match_type: app_commands.Choice[str] | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        records = await self.bot.db.list_recent_matches(
            interaction.guild_id,
            limit=limit,
            squad=squad.value if squad else None,
            match_type=match_type.value if match_type else None,
        )

        embed = discord.Embed(
            title=f"📜 {self.bot.settings.club_name} · 近期战报记录",
            color=COLOR_BRAND,
        )
        if not records:
            embed.description = "暂无符合条件的战报记录。打完比赛后可用 `/match record` 录入！"
            await interaction.response.send_message(embed=embed)
            return

        lines: list[str] = []
        for r in records:
            icon = "🟢" if r.result == "WIN" else ("🔴" if r.result == "LOSS" else "🟡")
            m_emoji = MAP_EMOJI.get(r.map_name, "🗺️")
            ev_tag = f" · *{r.event_name}*" if r.event_name else ""
            date_short = r.played_at[:10]
            lines.append(
                f"`#{r.id}` {icon} **{r.our_score}:{r.enemy_score}** vs **{r.opponent}** "
                f"｜ {m_emoji} {r.map_name} ({r.squad}/{r.match_type}){ev_tag} `{date_short}`"
            )

        embed.description = "\n".join(lines)[:4000]
        await interaction.response.send_message(embed=embed)

    @match_group.command(name="stats", description="统计战队总胜率、净胜分与各张地图强弱分布")
    @app_commands.describe(
        squad="按出战阵容筛选（留空统计全俱乐部）",
        match_type="按比赛性质筛选（留空合并训练赛与正式赛）",
        days="仅统计最近 N 天的数据（如 30 表示近一个月，留空统计全部历史）",
    )
    @app_commands.choices(squad=MATCH_SQUAD_CHOICES, match_type=MATCH_TYPE_CHOICES)
    async def match_stats(
        self,
        interaction: discord.Interaction,
        squad: app_commands.Choice[str] | None = None,
        match_type: app_commands.Choice[str] | None = None,
        days: app_commands.Range[int, 1, 3650] | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        stats = await self.bot.db.get_match_stats(
            interaction.guild_id,
            squad=squad.value if squad else None,
            match_type=match_type.value if match_type else None,
            days=days,
        )

        filters: list[str] = []
        if squad:
            filters.append(squad.name)
        if match_type:
            filters.append(match_type.name)
        if days:
            filters.append(f"近 {days} 天")
        subtitle = " · ".join(filters) if filters else "全部记录"

        embed = discord.Embed(
            title=f"📊 {self.bot.settings.club_name} · 战绩与地图池分析",
            description=f"筛选范围：**{subtitle}**",
            color=COLOR_BRAND,
        )
        if stats.total_matches == 0:
            embed.description += "\n\n*暂无比赛数据，使用 `/match record` 记录第一场战报吧！*"
            await interaction.response.send_message(embed=embed)
            return

        diff_str = f"+{stats.round_diff}" if stats.round_diff > 0 else str(stats.round_diff)
        embed.add_field(
            name="🏟️ 总场次",
            value=f"**{stats.total_matches}** 场 (`{stats.wins}W - {stats.losses}L - {stats.draws}D`)",
            inline=True,
        )
        embed.add_field(
            name="🔥 综合胜率",
            value=f"**{stats.win_rate:.1f}%**",
            inline=True,
        )
        embed.add_field(
            name="⚖️ 总净胜回合",
            value=f"`{diff_str}` (`{stats.rounds_won}:{stats.rounds_lost}`)",
            inline=True,
        )

        map_lines: list[str] = []
        for ms in stats.map_stats:
            emoji = MAP_EMOJI.get(ms.map_name, "🗺️")
            bar = _progress_bar(ms.win_rate, width=10)
            rd = f"+{ms.round_diff}" if ms.round_diff > 0 else str(ms.round_diff)
            map_lines.append(
                f"{emoji} **{ms.map_name:<8}** `{bar}` **{ms.win_rate:5.1f}%** "
                f"(`{ms.wins}W-{ms.losses}L`, 净胜 `{rd}`)"
            )

        embed.add_field(
            name="🗺️ 分地图胜率排行",
            value="\n".join(map_lines)[:1024],
            inline=False,
        )
        await interaction.response.send_message(embed=embed)

    @match_group.command(name="delete", description="【管理员】撤销删除一条误录的战报")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(match_id="战报 ID（如 12）")
    async def match_delete(
        self, interaction: discord.Interaction, match_id: int
    ) -> None:
        assert interaction.guild_id is not None
        ok = await self.bot.db.delete_match(interaction.guild_id, match_id)
        if not ok:
            await interaction.response.send_message(
                f"⚠️ 未找到战报 `#{match_id}`。", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"🗑️ 已删除战报记录 `#{match_id}`。", ephemeral=True
        )


async def setup(bot: TaotiehBot) -> None:
    await bot.add_cog(MatchesCog(bot))
