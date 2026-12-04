#!/usr/bin/env python3
"""Export pinned Git objects into a deterministic, unpatched source archive.

Working-tree modifications, ignored files, generated outputs and credentials are
never read into the archive. The optional local tree is only an object cache.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def object_available(repo, commit):
    return repo.exists() and subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", commit + "^{tree}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("source-repositories.lock.json"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--local-source", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    repos = manifest["repositories"]
    epoch = int(manifest["source_date_epoch"])
    if not repos or repos[0]["path"] != ".":
        parser.error("Manifest must begin with the top-level repository")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.cache.mkdir(parents=True, exist_ok=True)
    selected = []
    for item in repos:
        path, url, commit = item["path"], item["repository"], item["commit"]
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts or not re.fullmatch(r"[0-9a-f]{40}", commit):
            parser.error("Invalid manifest path or commit")
        local = args.local_source / path if args.local_source else None
        if local and object_available(local, commit):
            repo = local
        else:
            repo = args.cache / (hashlib.sha256(url.encode()).hexdigest()[:20] + ".git")
            if not object_available(repo, commit):
                if args.offline:
                    parser.error("Missing offline Git object: " + path + " " + commit)
                if not repo.exists():
                    run("git", "init", "--bare", str(repo), stdout=subprocess.DEVNULL)
                run("git", "-C", str(repo), "fetch", "--depth=1", url, commit)
        selected.append((item, repo))
    # Validate every selected submodule against the nearest selected parent.
    # Additional sources such as KleidiAI are handled separately by APKBUILD.
    by_path = {item["path"]: (item, repo) for item, repo in selected}
    for item, repo in selected[1:]:
        parent = PurePosixPath(item["path"]).parent
        while str(parent) not in by_path:
            parent = parent.parent
        parent_item, parent_repo = by_path[str(parent)]
        relative = str(PurePosixPath(item["path"]).relative_to(parent))
        entry = subprocess.check_output(
            ["git", "-C", str(parent_repo), "ls-tree", parent_item["commit"], "--", relative], text=True
        ).split()
        if len(entry) < 3 or entry[:3] != ["160000", "commit", item["commit"]]:
            parser.error("Submodule does not match parent gitlink: " + item["path"])
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    try:
        with temporary.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6) as zipped:
            with tarfile.open(fileobj=zipped, mode="w|", format=tarfile.GNU_FORMAT) as output:
                for item, repo in selected:
                    prefix = "executorch/" + (item["path"] + "/" if item["path"] != "." else "")
                    proc = subprocess.Popen(
                        ["git", "-C", str(repo), "archive", "--format=tar", item["commit"]], stdout=subprocess.PIPE
                    )
                    try:
                        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
                            for member in archive:
                                if member.islnk() or member.isdev() or member.isfifo():
                                    raise ValueError("Unexpected archive entry: " + member.name)
                                member.name = prefix + member.name
                                member.uid = member.gid = 0
                                member.uname = member.gname = "root"
                                member.mtime = epoch
                                member.pax_headers = {}
                                output.addfile(member, archive.extractfile(member) if member.isfile() else None)
                    finally:
                        proc.stdout.close()
                        if proc.wait():
                            raise RuntimeError("git archive failed: " + item["path"])
                data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
                member = tarfile.TarInfo("executorch/SOURCE-REPOSITORIES.json")
                member.size, member.mode, member.mtime = len(data), 0o644, epoch
                member.uname = member.gname = "root"
                output.addfile(member, io.BytesIO(data))
        os.replace(temporary, args.output)
    finally:
        if temporary.exists():
            temporary.unlink()
    digest = hashlib.sha512()
    with args.output.open("rb") as archive:
        for block in iter(lambda: archive.read(1024 * 1024), b""):
            digest.update(block)
    print(digest.hexdigest() + "  " + args.output.name)


if __name__ == "__main__":
    main()
