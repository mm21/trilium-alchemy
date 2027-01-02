"""
Entry point of `trilium-alchemy` CLI.

Planned commands:

- `extensions`
    - Manage extensions: List currently installed, install/uninstall/upgrade
    from filesystem dump/zip/git repo
        - User-defined destination note for extensions given by
        `#extensionsRoot` label
- `test`
    - Run sanity tests for ETAPI functionality
    - Run stress tests: generate hierarchy with many notes to stress test
    both Trilium itself and TriliumAlchemy
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from pydantic import ValidationError
from rich.console import Console
from typer import BadParameter, Context, Exit, Option

from ...core import Session
from ..config import Config, InstanceConfig
from . import db, fs, note, tree
from ._utils import (
    MainTyper,
    get_root_context,
    lookup_param_hint,
    setup_logging,
)

load_dotenv(find_dotenv(usecwd=True))

app = MainTyper(
    "trilium-alchemy",
    help="TriliumAlchemy CLI Toolkit",
)

_logger = logging.getLogger(__name__)


@app.callback()
def main(
    ctx: Context,
    host: str = Option(
        None,
        help="Trilium host, e.g. http://localhost:8080. Can also be set via TRILIUM_ALCHEMY_HOST environment variable.",
        envvar="TRILIUM_ALCHEMY_HOST",
    ),
    token: str | None = Option(
        None,
        help="ETAPI token",
        envvar="TRILIUM_ALCHEMY_TOKEN",
    ),
    password: str | None = Option(
        None,
        help="Trilium password",
        envvar="TRILIUM_ALCHEMY_PASSWORD",
    ),
    instance_name: str | None = Option(
        None,
        "--instance",
        help="Instance name as configured in .yaml",
        envvar="TRILIUM_ALCHEMY_INSTANCE",
    ),
    config_file: Path = Option(
        "trilium-alchemy.yaml",
        help=".yaml file containing instance info, only applicable with --instance",
        envvar="TRILIUM_ALCHEMY_CONFIG_FILE",
        dir_okay=False,
    ),
):
    console = Console()
    setup_logging(console)

    if instance_name:
        root_context = RootContext.from_config(
            ctx=ctx,
            console=console,
            instance_name=instance_name,
            config_file=config_file,
        )
    else:
        if not host:
            raise BadParameter(
                "either --host/--instance must be passed, or set TRILIUM_ALCHEMY_HOST/TRILIUM_ALCHEMY_INSTANCE environment variable",
                ctx=ctx,
                param_hint=["--host", "--instance"],
            )

        if not (token or password):
            raise BadParameter(
                "either --token/--password must be passed, or set TRILIUM_ALCHEMY_TOKEN/TRILIUM_ALCHEMY_PASSWORD environment variable",
                ctx=ctx,
                param_hint=["--token", "--password"],
            )

        instance = InstanceConfig(host=host, token=token, password=password)

        root_context = RootContext(
            ctx=ctx,
            console=console,
            instance=instance,
            from_file=False,
        )

    ctx.obj = root_context


app.add_typer(fs.app)
app.add_typer(db.app)
app.add_typer(tree.app)
app.add_typer(note.app)


@app.command()
def check(ctx: Context):
    """
    Check Trilium connection.
    """
    root_context = get_root_context(ctx)
    session = root_context.create_session()
    _logger.info(
        f"Connected to Trilium host '{session.host}', version {session.trilium_version}"
    )


def run():
    app()


@dataclass(kw_only=True)
class RootContext:
    ctx: Context
    console: Console
    instance: InstanceConfig
    from_file: bool

    @classmethod
    def from_config(
        cls,
        *,
        ctx: Context,
        console: Console,
        instance_name: str,
        config_file: Path,
    ) -> RootContext:
        # ensure config file exists
        if not config_file.is_file():
            raise BadParameter(
                message=f"file does not exist: {config_file}",
                ctx=ctx,
                param_hint=lookup_param_hint(ctx, "config_file"),
            )

        # get config from file
        try:
            config = Config.load_yaml(config_file)
        except (ValueError, ValidationError) as e:
            raise BadParameter(
                f"failed to load config file '{config_file}': {e}",
                ctx=ctx,
                param_hint=lookup_param_hint(ctx, "config_file"),
            ) from e

        # get instance from config
        instance = config.instances.get(instance_name)
        if not instance:
            raise BadParameter(
                f"instance '{instance_name}' not found in '{config_file}'",
                ctx=ctx,
                param_hint=lookup_param_hint(ctx, "instance_name"),
            )

        return RootContext(ctx=ctx, console=console, instance=instance, from_file=True)

    def create_session(self) -> Session:
        try:
            return self.instance.create_session()
        except Exception as e:
            # would have already logged error
            raise Exit(code=1) from e


if __name__ == "__main__":
    app()
