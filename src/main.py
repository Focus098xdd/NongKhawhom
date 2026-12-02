"""Entry point for Khawhom."""

from __future__ import annotations

from core import KhawhomBot, configure_logging, get_settings


def main() -> None:
    """Configure logging and start the bot."""
    settings = get_settings()
    configure_logging(settings.log_level, sink=settings.log_file or None)
    bot = KhawhomBot(settings=settings)
    bot.run()


if __name__ == "__main__":
    main()
