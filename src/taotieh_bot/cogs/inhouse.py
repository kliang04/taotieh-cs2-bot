"""5v5 in-house team splitting and CS2 BO1/BO3 map veto commands."""

from __future__ import annotations

from typing import TYPE_CHECKING
import discord
from discord import app_commands
from discord.ext import commands

from taotieh_bot.services.map_veto import MapVetoSession
from taotieh_bot.services.team_balancer import LobbyPlayer, split_teams
from taotieh_bot.views.scrim_views import (
    InhouseLobbyView,
    MapVetoView,
    QuickVetoLauncherView,
    build_split_embed,
    build_veto_embed,
)

if TYPE_CHECKING:
    from taotieh_bot.bot import TaotiehBot


class InhouseCog(commands.Cog):
    """5v5 内战分队与地图 Ban/Pick 模块。"""

    inhouse_group = app_commands.Group(
        name="inhouse",
        description="5v5 俱乐部内战组队大厅与语音频道快速分队",
        guild_only=True,
    )

    def __init__(self, bot: TaotiehBot) -> None:
        self.bot = bot

    @inhouse_group.command(
        name="lobby",
        description="开启一个交互式 5v5 内战上车面板（支持均衡/随机分队与一键进入地图 BP）",
    )
    @app_commands.describe(
        title="内战房间标题（默认：俱乐部 5v5 内战车队）",
        max_players="正选上场总人数（默认 10 人即 5v5）",
    )
    async def inhouse_lobby(
        self,
        interaction: discord.Interaction,
        title: str = "俱乐部 5v5 内战车队",
        max_players: app_commands.Range[int, 2, 20] = 10,
    ) -> None:
        assert interaction.guild_id is not None
        view = InhouseLobbyView(
            club_name=self.bot.settings.club_name,
            host_id=interaction.user.id,
            title=title,
            max_players=max_players,
        )
        # Auto-add the lobby creator as player #1
        view.queued_members[interaction.user.id] = interaction.user.display_name

        players = await self.bot.db.list_players(interaction.guild_id)
        profiles_by_uid = {p.user_id: p for p in players}
        embed = view.build_embed(profiles_by_uid)
        await interaction.response.send_message(embed=embed, view=view)

    @inhouse_group.command(
        name="voice_split",
        description="直接将你当前所在 Discord 语音频道里的真人成员一键分队（默认最多取 10 人）",
    )
    @app_commands.describe(
        mode="分队算法（均衡分队会结合已绑定的 Elo 与位置防止狙击/指挥扎堆）",
        max_players="上场总人数上限（默认 10 人）",
    )
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="⚖️ Elo + 位置均衡分队", value="balanced"),
            app_commands.Choice(name="🎲 纯随机分队", value="random"),
        ]
    )
    async def inhouse_voice_split(
        self,
        interaction: discord.Interaction,
        mode: app_commands.Choice[str] | None = None,
        max_players: app_commands.Range[int, 2, 20] = 10,
    ) -> None:
        assert interaction.guild_id is not None
        if (
            not isinstance(interaction.user, discord.Member)
            or interaction.user.voice is None
            or interaction.user.voice.channel is None
        ):
            await interaction.response.send_message(
                "⚠️ 请先进入一个 Discord 语音频道，再使用 `/inhouse voice_split`！",
                ephemeral=True,
            )
            return

        vchan = interaction.user.voice.channel
        assert interaction.guild is not None
        human_members: list[discord.Member] = []
        for uid in list(vchan.voice_states.keys()):
            member = interaction.guild.get_member(uid)
            if member is None:
                try:
                    member = await interaction.guild.fetch_member(uid)
                except discord.HTTPException:
                    continue
            if not member.bot:
                human_members.append(member)

        if len(human_members) < 2:
            await interaction.response.send_message(
                f"⚠️ 语音频道 **{vchan.name}** 内真人不足 2 人（当前 {len(human_members)} 人）。",
                ephemeral=True,
            )
            return

        players = await self.bot.db.list_players(interaction.guild_id)
        profiles = {p.user_id: p for p in players}

        lobby_players = [
            LobbyPlayer(
                user_id=m.id,
                display_name=profiles[m.id].ign if m.id in profiles else m.display_name,
                role=profiles[m.id].role if m.id in profiles else "Flex",
                elo=profiles[m.id].elo if m.id in profiles else None,
            )
            for m in human_members
        ]

        chosen_mode = "random" if (mode and mode.value == "random") else "balanced"
        result = split_teams(
            lobby_players,
            mode=chosen_mode,  # type: ignore[arg-type]
            max_active=max_players,
        )
        embed = build_split_embed(
            self.bot.settings.club_name,
            f"语音频道分队 · {vchan.name}",
            result,
        )
        launcher = QuickVetoLauncherView(self.bot.settings.club_name, result)
        await interaction.response.send_message(embed=embed, view=launcher)

    @app_commands.command(
        name="veto",
        description="发起 CS2 现役 7 图交互式地图 Ban/Pick 面板（支持 BO1 与 BO3 选图选边）",
    )
    @app_commands.guild_only()
    @app_commands.describe(
        captain_a="A 队队长（先手 Ban 图）",
        captain_b="B 队队长（后手 Ban 图）",
        series_format="赛制（BO1 或 BO3）",
        team_a_name="A 队名称（可选，默认 Team A 队长名）",
        team_b_name="B 队名称（可选，默认 Team B 队长名）",
    )
    @app_commands.choices(
        series_format=[
            app_commands.Choice(name="BO1（双败 Ban 至决胜图 + 选边）", value="BO1"),
            app_commands.Choice(name="BO3（标准赛事 Ban-Pick-选边-决胜图刀局）", value="BO3"),
        ]
    )
    async def start_veto(
        self,
        interaction: discord.Interaction,
        captain_a: discord.Member,
        captain_b: discord.Member,
        series_format: app_commands.Choice[str] | None = None,
        team_a_name: str | None = None,
        team_b_name: str | None = None,
    ) -> None:
        fmt = "BO3" if (series_format and series_format.value == "BO3") else "BO1"
        name_a = team_a_name.strip() if team_a_name else f"Team {captain_a.display_name}"
        name_b = team_b_name.strip() if team_b_name else f"Team {captain_b.display_name}"

        session = MapVetoSession(
            captain_a_id=captain_a.id,
            captain_b_id=captain_b.id,
            team_a_name=name_a,
            team_b_name=name_b,
            series_format=fmt,  # type: ignore[arg-type]
        )
        view = MapVetoView(self.bot.settings.club_name, session)
        embed = build_veto_embed(self.bot.settings.club_name, session)
        await interaction.response.send_message(
            content=f"🗺️ {captain_a.mention} vs {captain_b.mention} — **{fmt}** 地图 BP 开始！",
            embed=embed,
            view=view,
        )


async def setup(bot: TaotiehBot) -> None:
    await bot.add_cog(InhouseCog(bot))
