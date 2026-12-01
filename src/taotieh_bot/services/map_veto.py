"""CS2 Map Veto (Ban/Pick + Side Selection) state machine for BO1 and BO3."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal
from taotieh_bot.constants import ACTIVE_DUTY_MAPS

VetoFormat = Literal["BO1", "BO3"]
TeamKey = Literal["A", "B"]
ActionKind = Literal["BAN", "PICK", "SIDE"]
SideChoice = Literal["CT", "T"]


@dataclass(frozen=True)
class VetoStepSpec:
    team: TeamKey
    action: ActionKind


BO1_SEQUENCE: tuple[VetoStepSpec, ...] = (
    VetoStepSpec("A", "BAN"),
    VetoStepSpec("B", "BAN"),
    VetoStepSpec("A", "BAN"),
    VetoStepSpec("B", "BAN"),
    VetoStepSpec("A", "BAN"),
    VetoStepSpec("B", "BAN"),  # Leaves 1 decider map
    VetoStepSpec("A", "SIDE"),  # Team A chooses CT/T on decider
)

BO3_SEQUENCE: tuple[VetoStepSpec, ...] = (
    VetoStepSpec("A", "BAN"),
    VetoStepSpec("B", "BAN"),
    VetoStepSpec("A", "PICK"),  # Map 1 picked by A
    VetoStepSpec("B", "SIDE"),  # Team B chooses starting side on Map 1
    VetoStepSpec("B", "PICK"),  # Map 2 picked by B
    VetoStepSpec("A", "SIDE"),  # Team A chooses starting side on Map 2
    VetoStepSpec("A", "BAN"),
    VetoStepSpec("B", "BAN"),   # Leaves Map 3 (Decider, Knife round)
)


@dataclass
class PickedMapInfo:
    map_name: str
    picked_by: TeamKey | Literal["DECIDER"]
    side_chooser: TeamKey | None = None
    chosen_side: SideChoice | None = None


@dataclass
class MapVetoSession:
    captain_a_id: int
    captain_b_id: int
    team_a_name: str = "Team A"
    team_b_name: str = "Team B"
    series_format: VetoFormat = "BO1"
    map_pool: tuple[str, ...] = ACTIVE_DUTY_MAPS

    step_index: int = 0
    banned_maps: dict[str, TeamKey] = field(default_factory=dict)
    picked_maps: list[PickedMapInfo] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if len(self.map_pool) != 7:
            raise ValueError("标准 CS2 地图 BP 图池必须包含 7 张地图。")

    @property
    def sequence(self) -> tuple[VetoStepSpec, ...]:
        return BO1_SEQUENCE if self.series_format == "BO1" else BO3_SEQUENCE

    @property
    def is_finished(self) -> bool:
        return self.step_index >= len(self.sequence)

    @property
    def current_step(self) -> VetoStepSpec | None:
        if self.is_finished:
            return None
        return self.sequence[self.step_index]

    @property
    def active_captain_id(self) -> int | None:
        step = self.current_step
        if step is None:
            return None
        return self.captain_a_id if step.team == "A" else self.captain_b_id

    def team_name(self, team: TeamKey) -> str:
        return self.team_a_name if team == "A" else self.team_b_name

    @property
    def remaining_maps(self) -> list[str]:
        used = set(self.banned_maps.keys()) | {m.map_name for m in self.picked_maps}
        return [m for m in self.map_pool if m not in used]

    def prompt_text(self) -> str:
        step = self.current_step
        if step is None:
            return "✅ 地图 BP 已全部完成！"
        tname = self.team_name(step.team)
        cap_id = self.active_captain_id
        if step.action == "BAN":
            return f"🚫 请 **{tname}** (<@{cap_id}>) **Ban（禁用）** 一张地图"
        if step.action == "PICK":
            map_num = len(self.picked_maps) + 1
            return f"✅ 请 **{tname}** (<@{cap_id}>) **Pick（选择）** 图 {map_num}"
        target_map = self.picked_maps[-1].map_name
        return f"🛡️ 请 **{tname}** (<@{cap_id}>) 为 **{target_map}** 选择初始阵营（CT / T）"

    def choose_map(self, map_name: str, actor_team: TeamKey | None = None) -> None:
        step = self.current_step
        if step is None:
            raise ValueError("地图 BP 已结束。")
        if step.action not in ("BAN", "PICK"):
            raise ValueError("当前步骤需要选择阵营（CT / T），而不是地图。")
        if actor_team is not None and actor_team != step.team:
            raise ValueError(f"当前轮到 {self.team_name(step.team)} 操作。")
        if map_name not in self.remaining_maps:
            raise ValueError(f"地图 {map_name} 不可选或已被处理。")

        tname = self.team_name(step.team)
        if step.action == "BAN":
            self.banned_maps[map_name] = step.team
            self.logs.append(f"🚫 **{tname}** 禁用了 **{map_name}**")
        else:
            map_num = len(self.picked_maps) + 1
            self.picked_maps.append(PickedMapInfo(map_name=map_name, picked_by=step.team))
            self.logs.append(f"✅ **{tname}** 选择了 图 {map_num} **{map_name}**")

        self.step_index += 1

        # Check if 1 decider map remains after the final BAN
        rem = self.remaining_maps
        if len(rem) == 1:
            decider = rem[0]
            if self.series_format == "BO1" and self.step_index == 6:
                self.picked_maps.append(
                    PickedMapInfo(map_name=decider, picked_by="DECIDER")
                )
                self.logs.append(f"🔥 决胜图确定为 **{decider}**")
            elif self.series_format == "BO3" and self.step_index == len(self.sequence):
                self.picked_maps.append(
                    PickedMapInfo(map_name=decider, picked_by="DECIDER")
                )
                self.logs.append(f"🔥 图 3（决胜图）为 **{decider}**（🔪 刀局选边）")

    def choose_side(self, side: SideChoice, actor_team: TeamKey | None = None) -> None:
        step = self.current_step
        if step is None:
            raise ValueError("地图 BP 已结束。")
        if step.action != "SIDE":
            raise ValueError("当前步骤需要选择地图，而不是阵营。")
        if actor_team is not None and actor_team != step.team:
            raise ValueError(f"当前轮到 {self.team_name(step.team)} 选边。")
        if side not in ("CT", "T"):
            raise ValueError("阵营必须是 CT 或 T。")

        target = self.picked_maps[-1]
        target.side_chooser = step.team
        target.chosen_side = side
        tname = self.team_name(step.team)
        self.logs.append(f"🛡️ **{tname}** 在 **{target.map_name}** 选择了 **{side}** 开局")
        self.step_index += 1
