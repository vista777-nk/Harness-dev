"""Start the local Harness backend and open the system browser."""

from __future__ import annotations

import argparse
import contextlib
import socket
import sys
from dataclasses import replace
from pathlib import Path

import uvicorn

from .app import create_app
from .config import (
    bind_server_socket,
    clear_runtime,
    new_settings,
    write_runtime,
)
from .instance import InstanceLock, InstanceLockError
from .picker import child_main as picker_child_main


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="harness",
        description="Start the local Harness workbench backend.",
    )
    parser.add_argument("--home", type=Path, default=None, help="override the state directory")
    parser.add_argument("--port", type=int, default=None, help="bind one explicit port")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="do not open the system browser",
    )
    parser.add_argument(
        "--pick-directory",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--picker-output",
        type=Path,
        default=None,
        help=argparse.SUPPRESS,
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.pick_directory:
        if args.picker_output is None:
            print("--picker-output is required with --pick-directory", file=sys.stderr)
            return 2
        return picker_child_main(args.picker_output)
    settings = new_settings(home=args.home, open_browser=not args.no_browser)
    instance_lock = InstanceLock(settings.home / "backend.lock", timeout=0.0)
    try:
        instance_lock.acquire()
    except InstanceLockError:
        print(
            f"Harness backend is already running for this home: {settings.home}",
            file=sys.stderr,
        )
        return 2

    bound: socket.socket | None = None
    try:
        if args.port is not None:
            bound, port = bind_server_socket(
                [args.port], settings.host, allow_ephemeral=False
            )
        else:
            bound, port = bind_server_socket(settings.preferred_ports, settings.host)

        settings = replace(settings, port=port)
        write_runtime(settings)
        print(f"Harness backend: {settings.base_url}")
        print(f"Runtime file:    {settings.runtime_path}")
        print("Press Ctrl+C to stop.")

        try:
            app = create_app(settings)
            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    log_level="info",
                    access_log=False,
                    lifespan="on",
                    timeout_graceful_shutdown=5,
                )
            )

            def request_stop() -> None:
                server.should_exit = True

            app.state.stop_server = request_stop
            server.run(sockets=[bound])
        except KeyboardInterrupt:  # pragma: no cover - interactive path
            pass
    finally:
        if bound is not None:
            with contextlib.suppress(OSError):
                bound.close()
        clear_runtime(settings)
        instance_lock.release()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
