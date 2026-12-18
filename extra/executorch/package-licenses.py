#!/usr/bin/env python3
"""Retain root license/notice files for every bundled source repository."""
import argparse
import json
from pathlib import Path
import re
import shutil

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--repositories", nargs="+", required=True,
                    help="bundled repository paths relative to --source; . is ExecuTorch")
parser.add_argument("--kleidiai", type=Path, required=True)
parser.add_argument("--destination", type=Path, required=True)
args = parser.parse_args()
repos = [(path, args.source / path) for path in args.repositories]
repos.append(("kleidiai", args.kleidiai))
records = []
for relative, root in repos:
    target = args.destination / (relative if relative != "." else "executorch")
    found = []
    for path in sorted(root.iterdir()):
        if not re.match(r"^(licen[cs]es?|copying|copyright|notices?|authors)(\b|[._-])", path.name, re.I):
            continue
        target.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            shutil.copy2(path, target / path.name)
        elif path.is_dir():
            shutil.copytree(path, target / path.name, dirs_exist_ok=True)
        found.append(path.name)
    if not found:
        raise SystemExit("No root license/notice file found for bundled repository " + relative)
    records.append({"repository_path": relative, "files": found})
(args.destination / "LICENSE-MANIFEST.json").write_text(json.dumps(records, indent=2) + "\n")
