"""``pharma-infra neo4j local``: a local Neo4j in Docker for development.

The container listens on 127.0.0.1 only. Its data lives in a named volume, so
``stop`` and ``start`` keep the graph. The password goes to ``docker run``
through the child process environment, so it never appears in a logged command.
"""

from __future__ import annotations

import shlex

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraError

CONTAINER = "semantic-pharma-neo4j"
IMAGE = "neo4j:2026.06.0-enterprise"
VOLUME = "semantic-pharma-neo4j"
BOLT_PORT = 47687
HTTP_PORT = 47474
BOLT_URI = f"bolt://127.0.0.1:{BOLT_PORT}"
BROWSER_URL = f"http://127.0.0.1:{HTTP_PORT}"
DEFAULT_USERNAME = "neo4j"
MISSING = "missing"
ENV_NOTE = "Written by pharma-infra neo4j local start"

EPILOG = f"""\
actions:
  start   Start the container {CONTAINER}
          from {IMAGE}. Bolt is on {BOLT_URI}
          and the browser on {BROWSER_URL}.
          The data lives in the volume {VOLUME}, mounted at /data.
          A stopped container is started again. A running one is left alone.
          When .env has no NEO4J_URI, start offers to write NEO4J_URI and
          NEO4J_USERNAME for this container. It never replaces a NEO4J_URI.
  stop    Stop the container. The volume and its data stay.
  status  Print the container state and the bolt URI.

Needs: NEO4J_PASSWORD (start of a new container, at least 8 characters)
       NEO4J_USERNAME (default neo4j)
Neo4j sets the login only when the volume is new. To change the password
later, change it in Neo4j, or remove the container and the volume.
start accepts the Neo4j Enterprise license with
NEO4J_ACCEPT_LICENSE_AGREEMENT=yes, as the image requires.
Cost: none. Docker runs it on this machine.
"""


def _state(ctx: Context, assume: str) -> str:
    """The container state, such as running or exited, or ``missing``.

    A dry run prints the lookup and returns ``assume``.
    """
    done = ctx.execute(
        ["docker", "container", "inspect", "--format", "{{.State.Status}}", CONTAINER]
    )
    if ctx.dry_run:
        return assume
    if done.returncode == 0:
        return done.stdout.strip()
    if "no such" in (done.stdout + done.stderr).lower():
        return MISSING
    raise InfraError(f"docker container inspect failed: {done.stderr.strip()}")


def _docker_run(ctx: Context, username: str) -> None:
    """``docker run`` with NEO4J_AUTH in the child environment, not in the args."""
    args = [
        "docker", "run", "--detach", "--name", CONTAINER,
        "--publish", f"127.0.0.1:{BOLT_PORT}:7687",
        "--publish", f"127.0.0.1:{HTTP_PORT}:7474",
        "--env", "NEO4J_AUTH",
        "--env", "NEO4J_ACCEPT_LICENSE_AGREEMENT=yes",
        "--volume", f"{VOLUME}:/data",
        IMAGE,
    ]  # fmt: skip
    ctx.log(f"+ {shlex.join(args)}")
    ctx.log("  with NEO4J_AUTH=<NEO4J_USERNAME>/<NEO4J_PASSWORD> in its environment")
    if ctx.dry_run:
        return
    env = {**ctx.env, "NEO4J_AUTH": f"{username}/{ctx.get('NEO4J_PASSWORD')}"}
    returncode = ctx.shell(args, env, capture=False).returncode
    if returncode != 0:
        raise InfraError(f"docker run failed with exit code {returncode}")


def _offer_env(ctx: Context, username: str) -> None:
    """Offer to point .env at this container when it has no NEO4J_URI."""
    if ctx.get("NEO4J_URI"):
        return
    values = {"NEO4J_URI": BOLT_URI, "NEO4J_USERNAME": username}
    try:
        ctx.confirm(
            f"{ctx.env_file} has no NEO4J_URI. Write NEO4J_URI={BOLT_URI} and "
            f"NEO4J_USERNAME={username} there?"
        )
    except InfraError as err:
        lines = " ".join(f"{key}={value}" for key, value in values.items())
        ctx.log(f"Not writing .env ({err}). Add these lines by hand: {lines}")
        return
    ctx.save_env(values, ENV_NOTE)


def _start(ctx: Context) -> None:
    username = ctx.default_env("NEO4J_USERNAME", DEFAULT_USERNAME)
    state = _state(ctx, MISSING)
    match state:
        case "running":
            ctx.log(f"Container {CONTAINER} is already running.")
        case "created" | "exited":
            ctx.run(["docker", "start", CONTAINER])
        case "paused":
            ctx.run(["docker", "unpause", CONTAINER])
        case "restarting":
            ctx.log(f"Container {CONTAINER} is restarting. Check it with status.")
        case "missing":
            ctx.require_env("NEO4J_PASSWORD")
            _docker_run(ctx, username)
        case _:
            raise InfraError(
                f"Container {CONTAINER} is {state}. Remove it with "
                f"docker rm {CONTAINER}, then run start again."
            )
    ctx.log(f"Bolt: {BOLT_URI}  Browser: {BROWSER_URL}")
    _offer_env(ctx, username)


def _stop(ctx: Context) -> None:
    state = _state(ctx, "running")
    match state:
        case "missing":
            ctx.log(f"Container {CONTAINER} does not exist. Nothing to stop.")
        case "running" | "paused" | "restarting":
            ctx.run(["docker", "stop", CONTAINER])
            ctx.log(f"Stopped {CONTAINER}. The volume {VOLUME} keeps the data.")
        case _:
            ctx.log(f"Container {CONTAINER} is already stopped ({state}).")


def run(ctx: Context, action: str) -> int:
    """Start, stop or show the local Neo4j container. It costs nothing."""
    ctx.require_cmd("docker")
    match action:
        case "start":
            _start(ctx)
        case "stop":
            _stop(ctx)
        case "status":
            print(f"{CONTAINER}: {_state(ctx, '<state>')}")
            print(f"Bolt URI: {BOLT_URI}")
        case _:
            raise InfraError(f"unknown local action {action}")
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "local",
        "run a local Neo4j in Docker",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["start", "stop", "status"])
