"""CLI entrypoint for Taotieh Gaming CS2 Discord Bot."""

from __future__ import annotations

import logging
import sys

from taotieh_bot.bot import TaotiehBot
from taotieh_bot.config import Settings


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    try:
        settings = Settings.from_env()
    except ValueError as exc:
        logging.error("环境变量配置有误: %s", exc)
        sys.exit(1)

    if not settings.discord_token or settings.discord_token == "your_discord_bot_token_here":
        logging.error(
            "未检测到有效的 DISCORD_TOKEN！请复制 .env.example 为 .env 并填入你的 Discord Bot Token。"
        )
        sys.exit(1)

    bot = TaotiehBot(settings)
    bot.run(settings.discord_token, log_handler=None)


if __name__ == "__main__":
    main()
