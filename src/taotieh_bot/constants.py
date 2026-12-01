"""Constants and CS2 domain enumerations for Taotieh Gaming Bot."""

from __future__ import annotations

# CS2 现役 7 图（用于标准 BO1 / BO3 地图 BP）
ACTIVE_DUTY_MAPS: tuple[str, ...] = (
    "Mirage",
    "Dust2",
    "Inferno",
    "Nuke",
    "Ancient",
    "Train",
    "Anubis",
)

# 战报记录可选地图（含备选图池）
ALL_CS2_MAPS: tuple[str, ...] = (
    "Mirage",
    "Dust2",
    "Inferno",
    "Nuke",
    "Ancient",
    "Train",
    "Anubis",
    "Overpass",
    "Vertigo",
)

MAP_EMOJI: dict[str, str] = {
    "Mirage": "🏜️",
    "Dust2": "☀️",
    "Inferno": "🔔",
    "Nuke": "☢️",
    "Ancient": "🗿",
    "Train": "🚂",
    "Anubis": "🏺",
    "Overpass": "🌉",
    "Vertigo": "🏗️",
}

PLAYER_ROLES: dict[str, str] = {
    "IGL": "🧠 指挥 (IGL)",
    "AWPer": "🎯 狙击手 (AWPer)",
    "Entry": "⚡ 突破手 (Entry)",
    "Lurker": "🕵️ 自由人 (Lurker)",
    "Support": "🛡️ 主防/辅助 (Support)",
    "Flex": "🔄 全能补位 (Flex)",
}

SQUAD_TIERS: dict[str, str] = {
    "Main": "🏆 一队 (Main)",
    "Academy": "🌱 青训/二队 (Academy)",
    "Sub": "🔁 替补 (Sub)",
    "Member": "🎮 社员 (Member)",
}

SQUAD_ORDER: tuple[str, ...] = ("Main", "Academy", "Sub", "Member")

EVENT_TYPES: dict[str, str] = {
    "Scrim": "⚔️ 训练赛 (Scrim)",
    "Training": "🎯 跑图/战术复盘 (Training)",
    "Official": "🏆 正式比赛 (Official)",
    "Inhouse": "🎲 5v5 内战 (Inhouse)",
}

MATCH_TYPES: dict[str, str] = {
    "Scrim": "⚔️ 训练赛",
    "Official": "🏆 正式赛",
    "Tournament": "🥇 杯赛/联赛",
}

# Embed 主题色
COLOR_BRAND = 0xC8102E     # 饕餮赤红主色
COLOR_SUCCESS = 0x2ECC71   # 胜利 / 成功绿
COLOR_DANGER = 0xE74C3C    # 失利 / 关闭红
COLOR_WARNING = 0xF39C12   # 平局 / 提醒橙
COLOR_INFO = 0x3498DB      # 信息蓝
