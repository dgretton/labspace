"""Compile explicit rigid-site declarations for the continuous scene application."""

import argparse
import json
from pathlib import Path

from reconcile.core import canonical
from reconcile_plugins.site_scene import compile_scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--declaration", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with args.declaration.open("rb") as file:
        raw = file.read(2 * 1024 * 1024 + 1)
    if not 0 < len(raw) <= 2 * 1024 * 1024:
        raise ValueError("Explicit declaration within 2 MiB required")
    scene = compile_scene(json.loads(raw))
    with args.output.open("xb") as file:
        file.write(canonical(scene))


if __name__ == "__main__":
    main()
