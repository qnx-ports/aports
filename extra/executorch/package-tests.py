#!/usr/bin/env python3
"""Package generated CTest definitions, QNX test executables and their fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import struct


def qnx_executable(path):
    # Select 64-bit little-endian ELF executables that use the QNX dynamic
    # loader, on any architecture. Scripts and data files are skipped.
    with path.open("rb") as binary:
        header = binary.read(64)
        if len(header) != 64 or header[:6] != b"\x7fELF\x02\x01":
            return False
        phoff = struct.unpack_from("<Q", header, 32)[0]
        phentsize, phnum = struct.unpack_from("<HH", header, 54)
        for index in range(phnum):
            binary.seek(phoff + index * phentsize)
            program = binary.read(phentsize)
            if struct.unpack_from("<I", program)[0] == 3:
                offset = struct.unpack_from("<Q", program, 8)[0]
                size = struct.unpack_from("<Q", program, 32)[0]
                binary.seek(offset)
                return binary.read(size).rstrip(b"\0") == b"/usr/lib/ldqnx-64.so.2"
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--ctest", required=True)
    args = parser.parse_args()
    source, build, destination = args.source.resolve(), args.build.resolve(), args.destination
    definitions = json.loads(subprocess.check_output([args.ctest, "--test-dir", str(build), "--show-only=json-v1"]))
    if len(definitions["tests"]) != 78 or any("command" not in t for t in definitions["tests"]):
        parser.error("Expected all 78 built CTest entries; refusing an incomplete test package")
    destination.mkdir(parents=True, exist_ok=True)
    for path in build.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(build)
        target = destination / "build" / relative
        if path.name == "CTestTestfile.cmake":
            target.parent.mkdir(parents=True, exist_ok=True)
            depth = len(target.parent.relative_to(destination).parts)
            root = "/".join([".."] * depth)
            content = path.read_text().replace(str(build), "${_et_test_root}/build").replace(str(source), "${_et_test_root}/source")
            for test in definitions["tests"]:
                command = test["command"][0]
                if Path(command).name in ("cmake", "cmake3.5"):
                    content = content.replace(command, "/usr/bin/cmake")
            target.write_text('get_filename_component(_et_test_root "${CMAKE_CURRENT_LIST_DIR}/' + root + '" ABSOLUTE)\n' + content)
        elif path.suffix in (".pte", ".ptd"):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        elif os.access(path, os.X_OK):
            if qnx_executable(path):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
    # gflags' CMake driver and source-side deprecated flagfile are runtime inputs.
    for relative in ("third-party/gflags/cmake", "third-party/gflags/test"):
        shutil.copytree(source / relative, destination / "source" / relative, dirs_exist_ok=True)
    # Runtime executor test passes this source model via an ENVIRONMENT path.
    # Preserve the intermediate directory traversed before ../../../test/models.
    fixture = Path("test/models/deprecated/ModuleLinear-no-constant-segment.pte")
    (destination / "source" / fixture).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source / fixture, destination / "source" / fixture)
    (destination / "source/runtime/executor/test").mkdir(parents=True, exist_ok=True)
    for test in definitions["tests"]:
        for prop in test.get("properties", []):
            if prop["name"] == "WORKING_DIRECTORY":
                value = prop["value"]
                for original, replacement in ((str(build), "build"), (str(source), "source")):
                    if value == original or value.startswith(original + "/"):
                        (destination / replacement / value[len(original):].lstrip("/")).mkdir(parents=True, exist_ok=True)
    (destination / "build/third-party/gflags/Testing/Temporary").mkdir(parents=True, exist_ok=True)
    records = []
    for path in sorted(destination.rglob("*")):
        if path.is_file():
            records.append({"path": str(path.relative_to(destination)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (destination / "TEST-MANIFEST.json").write_text(json.dumps({"test_count": 78, "files": records}, indent=2) + "\n")


if __name__ == "__main__":
    main()
