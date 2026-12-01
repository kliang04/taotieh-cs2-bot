"""Player profile registration and club roster slash commands."""

from __future__ import annotations

from typing import TYPE_CHECKING
import discord
from discord import app_commands
from discord.ext import commands

from taotieh_bot.constants import (
    COLOR_BRAND,
    COLOR_SUCCESS,
    PLAYER_ROLES,
    SQUAD_ORDER,
    SQUAD_TIERS,
)
from taotieh_bot.database import PlayerProfile

if TYPE_CHECKING:
    from taotieh_bot.bot import TaotiehBot

ROLE_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in PLAYER_ROLES.items()
]
SQUAD_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in SQUAD_TIERS.items()
]


def _build_profile_embed(
    club_name: str,
    member: discord.abc.User,
    profile: PlayerProfile,
    attendance_count: int,
) -> discord.Embed:
    embed = discord.Embed(
        title=f"🪪 选手档案 · {profile.ign}",
        color=COLOR_BRAND,
    )
    embed.set_author(name=club_name)
    embed.set_thumbnail(url=member.display_avatar.url)

    embed.add_field(name="👤 Discord", value=f"<@{profile.user_id}>", inline=True)
    embed.add_field(
        name="🏷️ 阵容分组",
        value=SQUAD_TIERS.get(profile.squad, profile.squad),
        inline=True,
    )
    embed.add_field(
        name="🎯 主打位置",
        value=PLAYER_ROLES.get(profile.role, profile.role),
        inline=True,
    )
    embed.add_field(
        name="📈 竞技分 (Elo / Rating)",
        value=f"`{profile.elo}`" if profile.elo is not None else "*未填写*",
        inline=True,
    )
    embed.add_field(
        name="📅 累计出勤报名",
        value=f"`{attendance_count}` 次",
        inline=True,
    )
    embed.add_field(
        name="🗺️ 擅长地图",
        value=profile.fav_maps if profile.fav_maps else "*未填写*",
        inline=True,
    )

    links: list[str] = []
    if profile.steam_url:
        if profile.steam_url.startswith(("http://", "https://")):
            links.append(f"🔗 [Steam 主页]({profile.steam_url})")
        else:
            links.append(f"🎮 Steam: `{profile.steam_url}`")
    if profile.faceit_url:
        if profile.faceit_url.startswith(("http://", "https://")):
            links.append(f"🔗 [竞技平台主页]({profile.faceit_url})")
        else:
            links.append(f"🏅 竞技平台: `{profile.faceit_url}`")

    if links:
        embed.add_field(name="🌐 平台绑定", value=" ｜ ".join(links), inline=False)

    embed.set_footer(text=f"最后更新 (UTC): {profile.updated_at}")
    return embed


class RosterCog(commands.Cog):
    """队员档案与花名册管理模块。"""

    profile_group = app_commands.Group(
        name="profile",
        description="管理 CS2 俱乐部选手个人档案（Steam / Faceit / 位置 / 分组）",
        guild_only=True,
    )

    def __init__(self, bot: TaotiehBot) -> None:
        self.bot = bot

    @profile_group.command(name="set", description="创建或更新你自己的 CS2 选手档案")
    @app_commands.describe(
        ign="游戏内 ID（如 foger / s1mple）",
        role="主打位置",
        squad="所属阵容分组（默认社员，正式队员可选对应队伍）",
        elo="Faceit Elo 或 Premier 分数（可选，用于 5v5 内战均衡分队，如 2200）",
        steam_url="Steam 主页链接或好友代码（可选）",
        faceit_url="Faceit / 完美 / 5E 主页链接或 ID（可选）",
        fav_maps="擅长地图，逗号分隔（如 Mirage, Ancient）",
    )
    @app_commands.choices(role=ROLE_CHOICES, squad=SQUAD_CHOICES)
    async def profile_set(
        self,
        interaction: discord.Interaction,
        ign: str,
        role: app_commands.Choice[str],
        squad: app_commands.Choice[str] | None = None,
        elo: app_commands.Range[int, 100, 35000] | None = None,
        steam_url: str | None = None,
        faceit_url: str | None = None,
        fav_maps: str | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        existing = await self.bot.db.get_player(interaction.guild_id, interaction.user.id)
        chosen_squad = squad.value if squad else (existing.squad if existing else "Member")

        profile = await self.bot.db.upsert_player(
            guild_id=interaction.guild_id,
            user_id=interaction.user.id,
            ign=ign,
            squad=chosen_squad,
            role=role.value,
            elo=elo,
            steam_url=steam_url,
            faceit_url=faceit_url,
            fav_maps=fav_maps,
        )
        att = await self.bot.db.count_player_attendance(
            interaction.guild_id, interaction.user.id
        )
        embed = _build_profile_embed(
            self.bot.settings.club_name, interaction.user, profile, att
        )
        embed.color = COLOR_SUCCESS
        await interaction.response.send_message(
            "✅ 你的选手档案已保存！", embed=embed
        )

    @profile_group.command(
        name="admin_set", description="【管理员】代指定成员录入或修改阵容分组与档案"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        member="目标俱乐部成员",
        ign="游戏内 ID",
        squad="调整后的阵容分组（一队 / 青训 / 替补 / 社员）",
        role="主打位置",
        elo="竞技分数（可选）",
        steam_url="Steam 链接或好友代码（可选）",
        faceit_url="Faceit / 平台主页或 ID（可选）",
        fav_maps="擅长地图（可选）",
    )
    @app_commands.choices(squad=SQUAD_CHOICES, role=ROLE_CHOICES)
    async def profile_admin_set(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        ign: str,
        squad: app_commands.Choice[str],
        role: app_commands.Choice[str],
        elo: app_commands.Range[int, 100, 35000] | None = None,
        steam_url: str | None = None,
        faceit_url: str | None = None,
        fav_maps: str | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        profile = await self.bot.db.upsert_player(
            guild_id=interaction.guild_id,
            user_id=member.id,
            ign=ign,
            squad=squad.value,
            role=role.value,
            elo=elo,
            steam_url=steam_url,
            faceit_url=faceit_url,
            fav_maps=fav_maps,
        )
        att = await self.bot.db.count_player_attendance(
            interaction.guild_id, member.id
        )
        embed = _build_profile_embed(
            self.bot.settings.club_name, member, profile, att
        )
        embed.color = COLOR_SUCCESS
        await interaction.response.send_message(
            f"✅ 已更新 {member.mention} 的选手档案。", embed=embed
        )

    @profile_group.command(name="view", description="查看自己或其他队员的 CS2 档案卡片")
    @app_commands.describe(member="要查看的成员（留空则查看自己）")
    async def profile_view(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        target = member or interaction.user
        profile = await self.bot.db.get_player(interaction.guild_id, target.id)
        if profile is None:
            hint = (
                "可使用 `/profile set` 立即绑定你的档案！"
                if target.id == interaction.user.id
                else "该成员尚未绑定档案。"
            )
            await interaction.response.send_message(
                f"ℹ️ 未找到 **{target.display_name}** 的选手档案。{hint}",
                ephemeral=True,
            )
            return

        att = await self.bot.db.count_player_attendance(
            interaction.guild_id, target.id
        )
        embed = _build_profile_embed(
            self.bot.settings.club_name, target, profile, att
        )
        await interaction.response.send_message(embed=embed)

    @profile_group.command(name="remove", description="删除个人档案（管理员可指定移除成员）")
    @app_commands.describe(member="要移除档案的成员（仅管理员可指定他人）")
    async def profile_remove(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        target = member or interaction.user
        is_admin = (
            isinstance(interaction.user, discord.Member)
            and interaction.user.guild_permissions.manage_guild
        )
        if target.id != interaction.user.id and not is_admin:
            await interaction.response.send_message(
                "⛔ 只有服务器管理员可以移除他人的档案。", ephemeral=True
            )
            return

        deleted = await self.bot.db.remove_player(interaction.guild_id, target.id)
        if not deleted:
            await interaction.response.send_message(
                "ℹ️ 该成员当前没有登记档案。", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"🗑️ 已移除 **{target.display_name}** 的选手档案。", ephemeral=True
        )

    @app_commands.command(
        name="roster", description="查看俱乐部 CS2 战队花名册与分组名单"
    )
    @app_commands.guild_only()
    @app_commands.describe(squad="按指定阵容筛选（留空显示全部阵容）")
    @app_commands.choices(squad=SQUAD_CHOICES)
    async def roster_list(
        self,
        interaction: discord.Interaction,
        squad: app_commands.Choice[str] | None = None,
    ) -> None:
        assert interaction.guild_id is not None
        squad_filter = squad.value if squad else None
        players = await self.bot.db.list_players(interaction.guild_id, squad_filter)

        embed = discord.Embed(
            title=f"📋 {self.bot.settings.club_name} · 战队大名单",
            color=COLOR_BRAND,
        )
        if not players:
            embed.description = "当前还没有登记选手档案，快使用 `/profile set` 成为第一位登记队员吧！"
            await interaction.response.send_message(embed=embed)
            return

        tiers_to_show = (squad_filter,) if squad_filter else SQUAD_ORDER
        for tier in tiers_to_show:
            group = [p for p in players if p.squad == tier]
            if not group:
                continue
            elos = [p.elo for p in group if p.elo is not None]
            avg_txt = f" · 均分 `{sum(elos) // len(elos)}`" if elos else ""
            lines = []
            for p in group:
                role_label = PLAYER_ROLES.get(p.role, p.role)
                elo_badge = f" · `{p.elo}`" if p.elo is not None else ""
                lines.append(f"• **{p.ign}** (<@{p.user_id}>) — {role_label}{elo_badge}")

            embed.add_field(
                name=f"{SQUAD_TIERS.get(tier, tier)} ({len(group)}人{avg_txt})",
                value="\n".join(lines)[:1024],
                inline=False,
            )

        embed.set_footer(text=f"共登记 {len(players)} 名成员 · 使用 /profile set 更新个人资料")
        await interaction.response.send_message(embed=embed)


async def setup(bot: TaotiehBot) -> None:
    await bot.add_cog(RosterCog(bot))
