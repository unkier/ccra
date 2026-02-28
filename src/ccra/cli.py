"""CLI entry point for CCRA."""

from __future__ import annotations

import argparse
import logging
import sys

from ccra.config import load_config
from ccra.server import create_server


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ccra",
        description="Claude Code Remote Agents - Expose Claude Code agents as MCP tools",
    )
    parser.add_argument("config", help="Path to YAML config file")
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Enable verbose logging"
    )
    args = parser.parse_args()

    # Configure logging to stderr (stdout is the MCP stdio transport)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    try:
        config = load_config(args.config)
    except Exception as e:
        print(f"Error loading config: {e}", file=sys.stderr)
        sys.exit(1)

    server = create_server(config)
    server.run(transport="stdio")
