"""Interactive views for 5v5 in-house lobby, team split, and CS2 BO1/BO3 map veto."""

from __future__ import annotations

from typing import TYPE_CHECKING
import discord

from taotieh_bot.constants import (
    COLOR_BRAND,
    COLOR_INFO,
    COLOR_SUCCESS,
    MAP_EMOJI,
)
from taotieh_bot.database import PlayerProfile
from taotieh_bot.services.map_veto import MapVetoSession, SideChoice, VetoFormat
from taotieh_bot.services.team_balancer import LobbyPlayer, SplitMode, TeamSplitResult, split_teams

if TYPE_CHECKING:
    from taotieh_bot.bot import TaotiehBot


# ---------------------------------------------------------------------------
# CS2 Map Veto Embed & View
# ---------------------------------------------------------------------------


def build_veto_embed(club_name: str, session: MapVetoSession) -> discord.Embed:
    embed = discord.Embed(
        title=f"🗺️ CS2 地图 BP ({session.series_format}) · {session.team_a_name} vs {session.team_b_name}",
        description=session.prompt_text(),
        color=COLOR_SUCCESS if session.is_finished else COLOR_BRAND,
    )
    embed.set_author(name=club_name)

    embed.add_field(
        name=f"🅰️ {session.team_a_name} 队长",
        value=f"<@{session.captain_a_id}>",
        inline=True,
    )
    embed.add_field(
        name=f"🅱️ {session.team_b_name} 队长",
        value=f"<@{session.captain_b_id}>",
        inline=True,
    )

    if session.picked_maps:
        result_lines: list[str] = []
        for idx, pm in enumerate(session.picked_maps, start=1):
            emoji = MAP_EMOJI.get(pm.map_name, "🗺️")
            if pm.picked_by == "DECIDER":
                origin = "决胜图 (Decider)"
            else:
                origin = f"{session.team_name(pm.picked_by)} 自选图"

            if pm.chosen_side and pm.side_chooser:
                side_str = f"**{session.team_name(pm.side_chooser)}** 选 **{pm.chosen_side}** 开局"
            elif pm.picked_by == "DECIDER" and session.series_format == "BO3":
                side_str = "🔪 刀局定边 (Knife)"
            else:
                side_str = "⏳ 待选边"

            label = "决胜图" if session.series_format == "BO1" else f"Map {idx}"
            result_lines.append(f"**{label}**: {emoji} **{pm.map_name}** — {origin} · {side_str}")

        embed.add_field(
            name="🎯 比赛地图与选边",
            value="\n".join(result_lines),
            inline=False,
        )

    log_text = "\n".join(f"`{i}.` {line}" for i, line in enumerate(session.logs, start=1))
    embed.add_field(
        name="📜 BP 流程记录",
        value=log_text if log_text else "*等待第一步操作...*",
        inline=False,
    )
    return embed


class _MapActionButton(discord.ui.Button["MapVetoView"]):
    def __init__(
        self,
        map_name: str,
        *,
        row: int,
        style: discord.ButtonStyle,
        label: str,
        disabled: bool,
    ) -> None:
        super().__init__(
            label=label,
            emoji=MAP_EMOJI.get(map_name, "🗺️"),
            style=style,
            disabled=disabled,
            row=row,
        )
        self.map_name = map_name

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        await self.view.handle_map_click(interaction, self.map_name)


class _SideActionButton(discord.ui.Button["MapVetoView"]):
    def __init__(self, side: SideChoice) -> None:
        label = "选 CT (防守方)" if side == "CT" else "选 T (进攻方)"
        emoji = "🛡️" if side == "CT" else "💣"
        style = (
            discord.ButtonStyle.primary
            if side == "CT"
            else discord.ButtonStyle.danger
        )
        super().__init__(label=label, emoji=emoji, style=style, row=2)
        self.side: SideChoice = side

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        await self.view.handle_side_click(interaction, self.side)


class MapVetoView(discord.ui.View):
    def __init__(self, club_name: str, session: MapVetoSession) -> None:
        super().__init__(timeout=1800)  # 30 minutes active veto window
        self.club_name = club_name
        self.session = session
        self._rebuild_components()

    def _rebuild_components(self) -> None:
        self.clear_items()
        step = self.session.current_step
        picked_lookup = {
            pm.map_name: (idx + 1, pm)
            for idx, pm in enumerate(self.session.picked_maps)
        }

        for i, mname in enumerate(self.session.map_pool):
            row = 0 if i < 4 else 1
            if mname in self.session.banned_maps:
                by = self.session.banned_maps[mname]
                self.add_item(
                    _MapActionButton(
                        mname,
                        row=row,
                        style=discord.ButtonStyle.secondary,
                        label=f"Ban: {mname} ({by})",
                        disabled=True,
                    )
                )
            elif mname in picked_lookup:
                map_no, pm = picked_lookup[mname]
                tag = "Decider" if pm.picked_by == "DECIDER" else f"M{map_no}"
                self.add_item(
                    _MapActionButton(
                        mname,
                        row=row,
                        style=discord.ButtonStyle.primary,
                        label=f"{mname} ({tag})",
                        disabled=True,
                    )
                )
            else:
                if step is None or step.action == "SIDE":
                    style = discord.ButtonStyle.secondary
                    disabled = True
                elif step.action == "BAN":
                    style = discord.ButtonStyle.danger
                    disabled = False
                else:
                    style = discord.ButtonStyle.success
                    disabled = False
                self.add_item(
                    _MapActionButton(
                        mname,
                        row=row,
                        style=style,
                        label=mname,
                        disabled=disabled,
                    )
                )

        if step is not None and step.action == "SIDE":
            self.add_item(_SideActionButton("CT"))
            self.add_item(_SideActionButton("T"))

    def _check_turn(self, interaction: discord.Interaction) -> bool:
        expected = self.session.active_captain_id
        return expected is not None and interaction.user.id == expected

    async def handle_map_click(
        self, interaction: discord.Interaction, map_name: str
    ) -> None:
        if not self._check_turn(interaction):
            expected = self.session.active_captain_id
            await interaction.response.send_message(
                f"⏳ 当前轮到队长 <@{expected}> 进行操作。", ephemeral=True
            )
            return

        try:
            self.session.choose_map(map_name)
        except ValueError as exc:
            await interaction.response.send_message(f"⚠️ {exc}", ephemeral=True)
            return

        self._rebuild_components()
        if self.session.is_finished:
            self.stop()
        embed = build_veto_embed(self.club_name, self.session)
        await interaction.response.edit_message(embed=embed, view=self)

    async def handle_side_click(
        self, interaction: discord.Interaction, side: SideChoice
    ) -> None:
        if not self._check_turn(interaction):
            expected = self.session.active_captain_id
            await interaction.response.send_message(
                f"⏳ 当前轮到队长 <@{expected}> 进行选边。", ephemeral=True
            )
            return

        try:
            self.session.choose_side(side)
        except ValueError as exc:
            await interaction.response.send_message(f"⚠️ {exc}", ephemeral=True)
            return

        self._rebuild_components()
        if self.session.is_finished:
            self.stop()
        embed = build_veto_embed(self.club_name, self.session)
        await interaction.response.edit_message(embed=embed, view=self)


# ---------------------------------------------------------------------------
# Team Split Formatting & Quick Veto Launcher
# ---------------------------------------------------------------------------


def _format_team_member(p: LobbyPlayer, captain_id: int) -> str:
    crown = "👑 " if p.user_id == captain_id else "▫️ "
    elo_part = f" · `{p.elo}`" if p.elo is not None else ""
    return f"{crown}{p.mention} (`{p.display_name}` · {p.role}{elo_part})"


def build_split_embed(
    club_name: str,
    title: str,
    result: TeamSplitResult,
) -> discord.Embed:
    mode_label = "⚖️ Elo + 位置均衡分队" if result.mode == "balanced" else "🎲 纯随机分队"
    embed = discord.Embed(
        title=f"🎮 {title}",
        description=f"分队模式：**{mode_label}**（平均分差：`{result.elo_diff:.1f}`）",
        color=COLOR_INFO,
    )
    embed.set_author(name=club_name)

    team_a_str = "\n".join(
        _format_team_member(p, result.captain_a.user_id) for p in result.team_a
    )
    team_b_str = "\n".join(
        _format_team_member(p, result.captain_b.user_id) for p in result.team_b
    )

    embed.add_field(
        name=f"🅰️ Team {result.captain_a.display_name} (均分 {result.avg_elo_a:.0f})",
        value=team_a_str,
        inline=False,
    )
    embed.add_field(
        name=f"🅱️ Team {result.captain_b.display_name} (均分 {result.avg_elo_b:.0f})",
        value=team_b_str,
        inline=False,
    )

    if result.bench:
        bench_str = "、".join(p.mention for p in result.bench)
        embed.add_field(
            name=f"🪑 替补席 ({len(result.bench)})",
            value=bench_str,
            inline=False,
        )

    embed.set_footer(text="👑 代表推荐队长 · 可直接点击下方按钮启动地图 BP")
    return embed


class QuickVetoLauncherView(discord.ui.View):
    """Attached to voice_split results so captains can start BO1/BO3 veto in one click."""

    def __init__(self, club_name: str, split_result: TeamSplitResult) -> None:
        super().__init__(timeout=900)
        self.club_name = club_name
        self.split_result = split_result

    async def _start_veto(
        self, interaction: discord.Interaction, fmt: VetoFormat
    ) -> None:
        res = self.split_result
        session = MapVetoSession(
            captain_a_id=res.captain_a.user_id,
            captain_b_id=res.captain_b.user_id,
            team_a_name=f"Team {res.captain_a.display_name}",
            team_b_name=f"Team {res.captain_b.display_name}",
            series_format=fmt,
        )
        view = MapVetoView(self.club_name, session)
        embed = build_veto_embed(self.club_name, session)
        await interaction.response.send_message(embed=embed, view=view)

    @discord.ui.button(
        label="启动 BO1 地图 BP", emoji="🗺️", style=discord.ButtonStyle.primary
    )
    async def btn_bo1(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._start_veto(interaction, "BO1")

    @discord.ui.button(
        label="启动 BO3 地图 BP", emoji="🏆", style=discord.ButtonStyle.secondary
    )
    async def btn_bo3(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._start_veto(interaction, "BO3")


# ---------------------------------------------------------------------------
# Interactive 5v5 In-house Queue Lobby
# ---------------------------------------------------------------------------


class InhouseLobbyView(discord.ui.View):
    """Interactive 10-man queue card with Join, Leave, Split, and Map Veto."""

    def __init__(
        self,
        *,
        club_name: str,
        host_id: int,
        title: str = "俱乐部 5v5 内战车队",
        max_players: int = 10,
    ) -> None:
        super().__init__(timeout=3600)
        self.club_name = club_name
        self.host_id = host_id
        self.title = title
        self.max_players = max_players
        self.queued_members: dict[int, str] = {}  # user_id -> display_name
        self.last_split: TeamSplitResult | None = None
        self.closed = False
        self._sync_button_states()

    def _sync_button_states(self) -> None:
        has_split = self.last_split is not None and not self.closed
        self.btn_veto_bo1.disabled = not has_split
        self.btn_veto_bo3.disabled = not has_split
        if self.closed:
            for item in self.children:
                if isinstance(item, discord.ui.Button):
                    item.disabled = True

    def build_embed(self, profiles_by_uid: dict[int, PlayerProfile]) -> discord.Embed:
        if self.last_split is not None:
            embed = build_split_embed(self.club_name, self.title, self.last_split)
            status_txt = "🔴 已关闭" if self.closed else f"🟢 队列人数 {len(self.queued_members)}/{self.max_players}（可继续调整或重分）"
            embed.set_footer(text=f"{status_txt} · 房主可点击均衡/随机重分或启动 BP")
            return embed

        embed = discord.Embed(
            title=f"🎲 {self.title}",
            description=(
                "点击下方 **加入队列** 上车！\n"
                "已绑定 `/profile set` 的成员会自动读取 **擅长位置** 与 **Elo 分数** 用于均衡分队。"
            ),
            color=COLOR_BRAND,
        )
        embed.set_author(name=self.club_name)

        if self.queued_members:
            lines: list[str] = []
            for idx, (uid, dname) in enumerate(self.queued_members.items(), start=1):
                prof = profiles_by_uid.get(uid)
                if prof:
                    elo_s = f" · `{prof.elo}`" if prof.elo else ""
                    extra = f" ({prof.ign} · {prof.role}{elo_s})"
                else:
                    extra = f" ({dname} · 未绑档案)"
                wait_tag = " *(替补顺位)*" if idx > self.max_players else ""
                lines.append(f"`{idx}.` <@{uid}>{extra}{wait_tag}")
            queue_val = "\n".join(lines)
        else:
            queue_val = "*暂无人加入，快来抢沙发！*"

        embed.add_field(
            name=f"👥 当前队列 ({len(self.queued_members)}/{self.max_players})",
            value=queue_val[:1024],
            inline=False,
        )
        embed.set_footer(text="满 2 人即可测试分队，标准 5v5 建议凑齐 10 人后点击分队")
        return embed

    def _is_host_or_admin(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.host_id:
            return True
        return isinstance(interaction.user, discord.Member) and (
            interaction.user.guild_permissions.manage_guild
            or interaction.user.guild_permissions.move_members
        )

    async def _fetch_profiles(
        self, interaction: discord.Interaction
    ) -> dict[int, PlayerProfile]:
        if interaction.guild_id is None:
            return {}
        bot: TaotiehBot = interaction.client  # type: ignore[assignment]
        players = await bot.db.list_players(interaction.guild_id)
        return {p.user_id: p for p in players}

    async def _run_split(
        self, interaction: discord.Interaction, mode: SplitMode
    ) -> None:
        if not self._is_host_or_admin(interaction):
            await interaction.response.send_message(
                f"⛔ 只有房主 <@{self.host_id}> 或管理员可以执行分队。", ephemeral=True
            )
            return
        if len(self.queued_members) < 2:
            await interaction.response.send_message(
                "⚠️ 队列至少需要 2 名玩家才能分队。", ephemeral=True
            )
            return

        profiles = await self._fetch_profiles(interaction)
        lobby_players: list[LobbyPlayer] = []
        for uid, dname in self.queued_members.items():
            prof = profiles.get(uid)
            lobby_players.append(
                LobbyPlayer(
                    user_id=uid,
                    display_name=prof.ign if prof else dname,
                    role=prof.role if prof else "Flex",
                    elo=prof.elo if prof else None,
                )
            )

        self.last_split = split_teams(
            lobby_players, mode=mode, max_active=self.max_players
        )
        self._sync_button_states()
        embed = self.build_embed(profiles)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(
        label="加入队列", emoji="🎮", style=discord.ButtonStyle.success, row=0
    )
    async def btn_join(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        self.queued_members[interaction.user.id] = interaction.user.display_name
        self.last_split = None
        self._sync_button_states()
        profiles = await self._fetch_profiles(interaction)
        await interaction.response.edit_message(
            embed=self.build_embed(profiles), view=self
        )

    @discord.ui.button(
        label="退出队列", emoji="🚪", style=discord.ButtonStyle.secondary, row=0
    )
    async def btn_leave(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        if interaction.user.id not in self.queued_members:
            await interaction.response.send_message(
                "你当前不在队列中。", ephemeral=True
            )
            return
        self.queued_members.pop(interaction.user.id, None)
        self.last_split = None
        self._sync_button_states()
        profiles = await self._fetch_profiles(interaction)
        await interaction.response.edit_message(
            embed=self.build_embed(profiles), view=self
        )

    @discord.ui.button(
        label="均衡分队", emoji="⚖️", style=discord.ButtonStyle.primary, row=0
    )
    async def btn_balanced(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._run_split(interaction, "balanced")

    @discord.ui.button(
        label="随机分队", emoji="🎲", style=discord.ButtonStyle.primary, row=0
    )
    async def btn_random(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._run_split(interaction, "random")

    @discord.ui.button(
        label="进入 BO1 BP", emoji="🗺️", style=discord.ButtonStyle.secondary, row=1
    )
    async def btn_veto_bo1(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._launch_veto_from_lobby(interaction, "BO1")

    @discord.ui.button(
        label="进入 BO3 BP", emoji="🏆", style=discord.ButtonStyle.secondary, row=1
    )
    async def btn_veto_bo3(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._launch_veto_from_lobby(interaction, "BO3")

    @discord.ui.button(
        label="关闭大厅", emoji="🛑", style=discord.ButtonStyle.danger, row=1
    )
    async def btn_close(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        if not self._is_host_or_admin(interaction):
            await interaction.response.send_message(
                f"⛔ 只有房主 <@{self.host_id}> 或管理员可以关闭大厅。", ephemeral=True
            )
            return
        self.closed = True
        self._sync_button_states()
        self.stop()
        profiles = await self._fetch_profiles(interaction)
        await interaction.response.edit_message(
            embed=self.build_embed(profiles), view=self
        )

    async def _launch_veto_from_lobby(
        self, interaction: discord.Interaction, fmt: VetoFormat
    ) -> None:
        if self.last_split is None:
            await interaction.response.send_message(
                "⚠️ 请先完成分队再启动地图 BP。", ephemeral=True
            )
            return
        res = self.last_split
        session = MapVetoSession(
            captain_a_id=res.captain_a.user_id,
            captain_b_id=res.captain_b.user_id,
            team_a_name=f"Team {res.captain_a.display_name}",
            team_b_name=f"Team {res.captain_b.display_name}",
            series_format=fmt,
        )
        veto_view = MapVetoView(self.club_name, session)
        embed = build_veto_embed(self.club_name, session)
        await interaction.response.send_message(embed=embed, view=veto_view)
