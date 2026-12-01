# Taotieh CS2 Club Bot (饕餮 CS2 俱乐部管理机器人)

专为 **Taotieh Gaming（饕餮 CS2 俱乐部）** 打造的轻量级 Discord 管理机器人，基于 `Python 3.12` + `discord.py 2.x` + `SQLite` 构建。

支持 **战队花名册与选手档案**、**持久化约训/比赛报名面板**、**5v5 内战均衡分队与 CS2 现役图池交互式 Ban/Pick（BO1 & BO3）** 以及 **训练赛/正式赛战报与地图胜率统计**。

> 🔒 **隐私与防泄密设计**：仓库仅包含纯代码与配置模板（`.env.example`）。俱乐部真实名单、出勤记录和训练赛比分全部存储在运行时的本地 SQLite 数据库（`data/`）中，并已在 `.gitignore` 中严格排除，可安全设为公开或私有仓库。

---

## ✨ 核心功能

### 1. 🪪 队员档案与战队大名单 (`/profile`, `/roster`)
- 绑定游戏内 ID（IGN）、主打位置（`IGL` / `AWPer` / `Entry` / `Lurker` / `Support` / `Flex`）、竞技分（Faceit Elo / Premier）、Steam 与竞技平台主页、擅长地图。
- 支持 **一队 (Main)**、**青训/二队 (Academy)**、**替补 (Sub)**、**社员 (Member)** 四级分组。
- `/roster` 一键展示按梯队归类的俱乐部花名册与队伍平均分。

### 2. 📅 约训 / 比赛报名面板 (`/event`)
- `/event create` 发布带 **✅ 参加 / 🔄 替补 / ❌ 请假 / 🔒 截止** 交互按钮的报名卡片。
- **持久化按钮（Persistent Views）**：即使服务器或 Bot 重启，历史发布的报名按钮依然有效。
- `/event ping_missing` 自动比对目标梯队名单，**精准 `@` 提醒尚未表态（既没点参加也没请假）的队员**。

### 3. 🎲 5v5 内战分队 & 地图 BP (`/inhouse`, `/veto`)
- **内战上车大厅 (`/inhouse lobby`)**：10 人队列面板，支持一键 **Elo + 位置均衡分队**（自动错开双狙击/双指挥扎堆并最小化均分差）或 **纯随机分队**。
- **语音频道秒分 (`/inhouse voice_split`)**：直接读取你当前所在 Discord 语音频道的真人成员完成分队。
- **交互式 CS2 地图 BP (`/veto`)**：内置 CS2 现役 7 图（Mirage, Dust2, Inferno, Nuke, Ancient, Train, Anubis），完整支持 **BO1** 与 **BO3** 标准赛事 Ban/Pick 及 CT/T 选边流程。

### 4. 📊 训练赛与比赛战报统计 (`/match`)
- `/match record` 录入对手、地图、比分、赛事备注与本场 MVP，自动生成胜负战报卡片。
- `/match stats` 按梯队、赛事性质（训练赛/正式赛/杯赛）及时间范围汇总**总胜率、净胜回合与各张地图胜率条形图**，直观掌握队伍强图与短板。

---

## 🚀 快速开始

### 第一步：在 Discord 开发者后台创建 Bot
1. 打开 [Discord Developer Portal](https://discord.com/developers/applications)，点击 **New Application** 创建应用（例如命名为 `Taotieh Manager`）。
2. 进入左侧 **Bot** 页面，点击 **Reset Token** 获取你的 `DISCORD_TOKEN`（妥善保管，切勿上传到公开仓库）。
   - *注：本机器人无需开启任何受限特权网关意图（Privileged Gateway Intents），开箱即用。*
3. 进入左侧 **OAuth2 -> URL Generator**：
   - **Scopes** 勾选：`bot` 和 `applications.commands`
   - **Bot Permissions** 勾选：`Send Messages`、`Embed Links`、`Read Message History`、`Mention Everyone`（用于活动提醒身份组）、`Connect`（用于读取语音频道分队）
4. 复制底部生成的链接并在浏览器打开，将 Bot 邀请进你们俱乐部的 Discord 服务器。

### 第二步：配置环境变量
```bash
cp .env.example .env
```
编辑 `.env` 文件：
```ini
DISCORD_TOKEN=填入你的_Bot_Token
# 强烈建议填入俱乐部 Discord 服务器 ID（右键服务器图标 -> 复制服务器 ID），斜杠命令可秒级生效
DISCORD_GUILD_ID=123456789012345678
CLUB_NAME=Taotieh Gaming 饕餮俱乐部
DATABASE_PATH=data/taotieh.db
```

### 第三步：运行机器人

#### 方式 A：本地 Python 运行
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e .
python -m taotieh_bot
```

#### 方式 B：Docker 一键部署（推荐云服务器常驻）
```bash
docker compose up -d --build
```
数据库文件会自动持久化挂载在宿主机的 `./data/taotieh.db`。

---

## 📋 指令速查表

| 指令 | 说明 | 权限 |
| :--- | :--- | :--- |
| `/help` | 查看机器人全部功能速查指南 | 全员 |
| `/profile set` | 登记/修改自己的 IGN、位置、Elo、Steam/Faceit | 全员 |
| `/profile view [member]` | 查看个人或队友选手卡片与出勤次数 | 全员 |
| `/profile admin_set` | 代成员录入档案或调整一队/青训/替补分组 | 管理员 |
| `/profile remove [member]` | 删除个人档案（管理员可指定他人） | 全员/管理 |
| `/roster [squad]` | 查看俱乐部花名册与各队均分 | 全员 |
| `/event create` | 发布带持久化按钮的约训/比赛/内战报名面板 | 全员 |
| `/event list` | 查看当前开放报名的活动及跳转链接 | 全员 |
| `/event ping_missing` | 自动 `@` 提醒未表态的目标梯队成员 | 全员 |
| `/event close` | 截止指定活动报名 | 发起人/管理 |
| `/inhouse lobby` | 开启交互式 5v5 内战上车队列面板 | 全员 |
| `/inhouse voice_split` | 将当前所在语音频道的成员一键均衡/随机分队 | 全员 |
| `/veto` | 启动 CS2 现役 7 图 BO1 / BO3 交互式 Ban/Pick | 全员 |
| `/match record` | 登记一场训练赛或正式赛单图比分 | 全员 |
| `/match recent` | 浏览近期比赛战报记录 | 全员 |
| `/match stats` | 查看总战绩与各张地图胜率排行条形图 | 全员 |
| `/match delete` | 删除误录的战报 | 管理员 |

---

## 🧪 运行测试

```bash
pip install -e ".[dev]"
pytest -v
```

## 📄 License

[MIT](LICENSE)
