"""Event/scrim RSVP creation, listing, closing, and missing-player reminder commands."""

from __future__ import annotations

from typing import TYPE_CHECKING
import discord
from discord import app_commands
from discord.ext import commands

from taotieh_bot.constants import (
    COLOR_BRAND,
    EVENT_TYPES,
    SQUAD_TIERS,
)
from taotieh_bot.views.event_view import EventRsvpView, build_event_embed

if TYPE_CHECKING:
    from taotieh_bot.bot import TaotiehBot

EVENT_TYPE_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in EVENT_TYPES.items()
]
SQUAD_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in SQUAD_TIERS.items()
]


class EventsCog(commands.Cog):
    """约训、比赛与跑图活动报名管理模块。"""

    event_group = app_commands.Group(
        name="event",
        description="发起与管理训练赛、跑图复盘、正式赛及内战报名面板",
        guild_only=True,
    )

    def __init__(self, bot: TaotiehBot) -> None:
        self.bot = bot

    @event_group.command(name="create", description="发布一张带参加/替补/请假按钮的活动报名面板")
    @app_commands.describe(
        title="活动标题（如 vs UCL BO3 训练赛 / Mirage+Ancient 跑图）",
        scheduled_time="活动时间（如 周五 20:00 UK / 今晚 21:00）",
        event_type="活动类型",
        max_players="正选人数上限（默认 5 人，内战可填 10）",
        target_squad="面向阵容分组（留空为全员开放；设置后可用 ping_missing 一键催促未填队员）",
        ping_role="发布时顺便 @提醒的身份组（可选）",
        notes="补充说明，如服务器 IP、跑图重点、对手水平等（可选）",
    )
    @app_commands.choices(event_type=EVENT_TYPE_CHOICES, target_squad=SQUAD_CHOICES)
    async def event_create(
        self,
        interaction: discord.Interaction,
        title: str,
        scheduled_time: str,
        event_type: app_commands.Choice[str],
        max_players: app_commands.Range[int, 2, 30] = 5,
        target_squad: app_commands.Choice[str] | None = None,
        ping_role: discord.Role | None = None,
        notes: str | None = None,
    ) -> None:
        assert interaction.guild_id is not None

        event = await self.bot.db.create_event(
            guild_id=interaction.guild_id,
            title=title,
            event_type=event_type.value,
            scheduled_time=scheduled_time,
            creator_id=interaction.user.id,
            max_players=max_players,
            target_squad=target_squad.value if target_squad else None,
            notes=notes,
        )

        players = await self.bot.db.list_players(interaction.guild_id)
        profiles_by_uid = {p.user_id: p for p in players}
        embed = build_event_embed(
            self.bot.settings.club_name, event, [], profiles_by_uid
        )

        content = f"📢 {ping_role.mention} 新活动开始报名！" if ping_role else None
        allowed = discord.AllowedMentions(roles=True, users=True)
        await interaction.response.send_message(
            content=content,
            embed=embed,
            view=EventRsvpView(),
            allowed_mentions=allowed,
        )
        sent = await interaction.original_response()
        await self.bot.db.attach_event_message(event.id, sent.channel.id, sent.id)

    @event_group.command(name="list", description="查看当前正在开放报名的俱乐部活动")
    async def event_list(self, interaction: discord.Interaction) -> None:
        assert interaction.guild_id is not None
        events = await self.bot.db.list_open_events(interaction.guild_id, limit=10)
        embed = discord.Embed(
            title=f"📅 {self.bot.settings.club_name} · 进行中的活动报名",
            color=COLOR_BRAND,
        )
        if not events:
            embed.description = "当前没有开放报名的活动。可使用 `/event create` 发起约训或内战！"
            await interaction.response.send_message(embed=embed)
            return

        lines: list[str] = []
        for ev in events:
            rsvps = await self.bot.db.get_rsvps(ev.id)
            going_cnt = sum(1 for r in rsvps if r.status == "going")
            jump = (
                f" · [跳转面板](https://discord.com/channels/{ev.guild_id}/{ev.channel_id}/{ev.message_id})"
                if ev.channel_id and ev.message_id
                else ""
            )
            etype = EVENT_TYPES.get(ev.event_type, ev.event_type)
            lines.append(
                f"**#{ev.id}** {etype} **{ev.title}**\n"
                f"┗ 🕒 `{ev.scheduled_time}` ｜ ✅ `{going_cnt}/{ev.max_players}`{jump}"
            )
        embed.description = "\n\n".join(lines)
        await interaction.response.send_message(embed=embed)

    @event_group.command(
        name="ping_missing",
        description="一键 @提醒尚未对指定活动表态（未参加也未请假）的阵容队员",
    )
    @app_commands.describe(
        event_id="活动 ID（面板底部显示的 #数字）",
        squad="指定要检查的分组（若活动已设目标分组则默认按活动分组检查，否则默认检查一队 Main）",
    )
    @app_commands.choices(squad=SQUAD_CHOICES)
    async def event_ping_missing(
        self,
        interaction: discord.Interaction,
        event_id: int,
        squad: app_commands.Choice[str] | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        event = await self.bot.db.get_event_by_id(event_id)
        if event is None or event.guild_id != interaction.guild_id:
            await interaction.response.send_message(
                f"⚠️ 未找到 ID 为 `#{event_id}` 的活动。", ephemeral=True
            )
            return

        target_tier = (
            squad.value
            if squad
            else (event.target_squad if event.target_squad else "Main")
        )
        roster = await self.bot.db.list_players(interaction.guild_id, target_tier)
        if not roster:
            await interaction.response.send_message(
                f"ℹ️ `{SQUAD_TIERS.get(target_tier, target_tier)}` 分组暂无已登记档案的队员。",
                ephemeral=True,
            )
            return

        rsvps = await self.bot.db.get_rsvps(event.id)
        responded_ids = {r.user_id for r in rsvps}
        missing = [p for p in roster if p.user_id not in responded_ids]

        if not missing:
            await interaction.response.send_message(
                f"🎉 `{SQUAD_TIERS.get(target_tier, target_tier)}` 全员均已表态，无需催促！",
                ephemeral=True,
            )
            return

        mentions = " ".join(f"<@{p.user_id}>" for p in missing)
        jump = (
            f"\n👉 报名面板：https://discord.com/channels/{event.guild_id}/{event.channel_id}/{event.message_id}"
            if event.channel_id and event.message_id
            else ""
        )
        await interaction.response.send_message(
            f"🔔 **出勤表态提醒**（活动 `#{event.id}` **{event.title}** · `{event.scheduled_time}`）：\n"
            f"{mentions} 请尽快点击报名面板选择 **参加 / 替补 / 请假**！{jump}",
            allowed_mentions=discord.AllowedMentions(users=True),
        )

    @event_group.command(name="close", description="按活动 ID 截止指定活动的报名")
    @app_commands.describe(event_id="活动 ID（面板底部显示的 #数字）")
    async def event_close(
        self, interaction: discord.Interaction, event_id: int
    ) -> None:
        assert interaction.guild_id is not None
        event = await self.bot.db.get_event_by_id(event_id)
        if event is None or event.guild_id != interaction.guild_id:
            await interaction.response.send_message(
                f"⚠️ 未找到 ID 为 `#{event_id}` 的活动。", ephemeral=True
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
                "⛔ 只有活动发起人或管理员可以关闭报名。", ephemeral=True
            )
            return

        updated = await self.bot.db.set_event_status(event_id, "closed")
        assert updated is not None

        # Try updating original message embed if accessible
        if updated.channel_id and updated.message_id and interaction.guild:
            ch = interaction.guild.get_channel(updated.channel_id)
            if isinstance(ch, discord.TextChannel):
                try:
                    msg = await ch.fetch_message(updated.message_id)
                    rsvps = await self.bot.db.get_rsvps(updated.id)
                    players = await self.bot.db.list_players(interaction.guild_id)
                    profiles = {p.user_id: p for p in players}
                    embed = build_event_embed(
                        self.bot.settings.club_name, updated, rsvps, profiles
                    )
                    await msg.edit(embed=embed, view=EventRsvpView())
                except discord.HTTPException:
                    pass

        await interaction.response.send_message(
            f"🔒 活动 `#{event_id}` (**{updated.title}**) 已截止报名。"
        )


async def setup(bot: TaotiehBot) -> None:
    await bot.add_cog(EventsCog(bot))
