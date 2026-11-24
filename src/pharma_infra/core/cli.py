"""Command registration. Each platform module adds its own commands and help.

A module defines ``register(group)`` and calls ``group.command(...)`` once per
command, passing the handler that runs it. ``pharma_infra.cli`` builds the
parser from those modules, so a new command touches only its own module.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass

from pharma_infra.core.context import Context

Handler = Callable[[argparse.Namespace, Context], int]


def flags_parser() -> argparse.ArgumentParser:
    """``--dry-run`` and ``--yes``, accepted after every command name."""
    flags = argparse.ArgumentParser(add_help=False)
    flags.add_argument(
        "--dry-run", action="store_true", help="print commands without running them"
    )
    flags.add_argument(
        "--yes", "-y", action="store_true", help="answer yes to every confirmation"
    )
    return flags


@dataclass
class CommandGroup:
    """The commands under one platform, such as ``pharma-infra fabric``."""

    commands: argparse._SubParsersAction[argparse.ArgumentParser]
    flags: argparse.ArgumentParser

    def command(
        self, name: str, help_text: str, epilog: str, handler: Handler
    ) -> argparse.ArgumentParser:
        parser = self.commands.add_parser(
            name,
            parents=[self.flags],
            help=help_text,
            description=help_text,
            epilog=epilog,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        parser.set_defaults(handler=handler)
        return parser


def add_group(
    platforms: argparse._SubParsersAction[argparse.ArgumentParser],
    flags: argparse.ArgumentParser,
    name: str,
    help_text: str,
) -> CommandGroup:
    commands = platforms.add_parser(name, help=help_text).add_subparsers(
        dest="command", required=True
    )
    return CommandGroup(commands, flags)
