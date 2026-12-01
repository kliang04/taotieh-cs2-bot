"""Persistent RSVP buttons and embed builder for club events/scrims."""

from __future__ import annotations

from typing import TYPE_CHECKING
import discord

from taotieh_bot.constants import (
    COLOR_BRAND,
    COLOR_DANGER,
    EVENT_TYPES,
    PLAYER_ROLES,
    SQUAD_TIERS,
)
from taotieh_bot.database import ClubEvent, EventRsvp, PlayerProfile, RsvpStatus

if TYPE_CHECKING:
    from taotieh_bot.bot import TaotiehBot


def _format_rsvp_line(
    idx: int,
    rsvp: EventRsvp,
    profile: PlayerProfile | None,
    *,
    max_players: int | None = None,
) -> str:
    base = f"<@{rsvp.user_id}>"
    if profile:
        role_short = profile.role
        elo_str = f" · `{profile.elo}`" if profile.elo else ""
        base += f" ({profile.ign} · {role_short}{elo_str})"
    if max_players is not None and idx > max_players:
        base += " *(候补)*"
    return f"`{idx}.` {base}"


def build_event_embed(
    club_name: str,
    event: ClubEvent,
    rsvps: list[EventRsvp],
    profiles_by_uid: dict[int, PlayerProfile],
) -> discord.Embed:
    is_open = event.status == "open"
    type_label = EVENT_TYPES.get(event.event_type, event.event_type)
    status_prefix = "" if is_open else "🔒 [已截止] "

    embed = discord.Embed(
        title=f"{status_prefix}{type_label} · {event.title}",
        color=COLOR_BRAND if is_open else COLOR_DANGER,
    )
    embed.set_author(name=club_name)

    going = [r for r in rsvps if r.status == "going"]
    subs = [r for r in rsvps if r.status == "sub"]
    absent = [r for r in rsvps if r.status == "absent"]

    squad_label = (
        SQUAD_TIERS.get(event.target_squad, event.target_squad)
        if event.target_squad
        else "全员开放 (All)"
    )

    embed.add_field(name="🕒 时间", value=event.scheduled_time, inline=True)
    embed.add_field(name="🎯 面向对象", value=squad_label, inline=True)
    embed.add_field(
        name="📊 状态",
        value=f"🟢 报名中 ({len(going)}/{event.max_players})"
        if is_open
        else f"🔴 已截止 ({len(going)}/{event.max_players})",
        inline=True,
    )

    if event.notes:
        embed.add_field(name="📝 备注说明", value=event.notes, inline=False)

    going_text = (
        "\n".join(
            _format_rsvp_line(
                i + 1, r, profiles_by_uid.get(r.user_id), max_players=event.max_players
            )
            for i, r in enumerate(going)
        )
        if going
        else "*暂无人报名*"
    )
    subs_text = (
        "\n".join(
            _format_rsvp_line(i + 1, r, profiles_by_uid.get(r.user_id))
            for i, r in enumerate(subs)
        )
        if subs
        else "*暂无*"
    )
    absent_text = (
        "\n".join(f"<@{r.user_id}>" for r in absent) if absent else "*暂无*"
    )

    embed.add_field(
        name=f"✅ 参加 ({len(going)}/{event.max_players})",
        value=going_text[:1024],
        inline=False,
    )
    embed.add_field(
        name=f"🔄 替补待命 ({len(subs)})",
        value=subs_text[:1024],
        inline=True,
    )
    embed.add_field(
        name=f"❌ 请假 ({len(absent)})",
        value=absent_text[:1024],
        inline=True,
    )

    embed.set_footer(text=f"活动 ID: #{event.id} · 点击下方按钮更新你的出勤状态")
    return embed


class EventRsvpView(discord.ui.View):
    """Persistent view (timeout=None) registered globally in setup_hook."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def _handle_rsvp(
        self, interaction: discord.Interaction, status: RsvpStatus
    ) -> None:
        if interaction.message is None or interaction.guild_id is None:
            await interaction.response.send_message(
                "❌ 无法在私聊中使用活动报名面板。", ephemeral=True
            )
            return

        bot: TaotiehBot = interaction.client  # type: ignore[assignment]
        event = await bot.db.get_event_by_message(interaction.message.id)
        if event is None:
            await interaction.response.send_message(
                "⚠️ 找不到对应的活动记录（可能已被删除）。", ephemeral=True
            )
            return

        if event.status != "open":
            await interaction.response.send_message(
                "🔒 该活动报名已截止，如需调整请联系发起人或管理员。", ephemeral=True
            )
            return

        rsvps = await bot.db.set_rsvp(event.id, interaction.user.id, status)
        players = await bot.db.list_players(interaction.guild_id)
        profiles_by_uid = {p.user_id: p for p in players}

        embed = build_event_embed(
            bot.settings.club_name, event, rsvps, profiles_by_uid
        )
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(
        label="参加",
        emoji="✅",
        style=discord.ButtonStyle.success,
        custom_id="taotieh:rsvp:going",
    )
    async def btn_going(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._handle_rsvp(interaction, "going")

    @discord.ui.button(
        label="替补",
        emoji="🔄",
        style=discord.ButtonStyle.primary,
        custom_id="taotieh:rsvp:sub",
    )
    async def btn_sub(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._handle_rsvp(interaction, "sub")

    @discord.ui.button(
        label="请假",
        emoji="❌",
        style=discord.ButtonStyle.secondary,
        custom_id="taotieh:rsvp:absent",
    )
    async def btn_absent(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self._handle_rsvp(interaction, "absent")

    @discord.ui.button(
        label="截止/重开",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="taotieh:rsvp:toggle_lock",
    )
    async def btn_toggle_lock(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        if interaction.message is None or interaction.guild_id is None:
            return

        bot: TaotiehBot = interaction.client  # type: ignore[assignment]
        event = await bot.db.get_event_by_message(interaction.message.id)
        if event is None:
            await interaction.response.send_message(
                "⚠️ 找不到对应的活动记录。", ephemeral=True
            )
            return

        is_admin = (
            isinstance(interaction.user, discord.Member)
            and (
                interaction.user.guild_permissions.manage_guild
                or interaction.user.guild_permissions.manage_events
            )
        )
        if interaction.user.id != event.creator_id and not is_admin:
            await interaction.response.send_message(
                "⛔ 只有活动发起人或服务器管理员可以截止/重开报名。", ephemeral=True
            )
            return

        new_status = "closed" if event.status == "open" else "open"
        updated = await bot.db.set_event_status(event.id, new_status)
        assert updated is not None

        rsvps = await bot.db.get_rsvps(updated.id)
        players = await bot.db.list_players(interaction.guild_id)
        profiles_by_uid = {p.user_id: p for p in players}

        embed = build_event_embed(
            bot.settings.club_name, updated, rsvps, profiles_by_uid
        )
        await interaction.response.edit_message(embed=embed, view=self)
