"""Entrypoint: ``python -m src.main --bot ai_models --slot morning``."""

from __future__ import annotations

import argparse
import logging

from .bots import ai_models, dev_growth, print_trends

BOTS = {
    "ai_models": ai_models,
    "dev_growth": dev_growth,
    "print_trends": print_trends,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tg-digest")
    parser.add_argument("--bot", required=True, choices=sorted(BOTS))
    parser.add_argument("--slot", default="", help="morning | midday | evening | ...")
    parser.add_argument("--dry-run", action="store_true", help="print instead of sending")
    parser.add_argument("--collect-only", action="store_true", help="only list candidates")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    bot = BOTS[args.bot]
    slot = args.slot or "morning"
    bot.run(slot, dry_run=args.dry_run, collect_only=args.collect_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
