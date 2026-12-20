"""Compare the net content of a build output directory after a failing command."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys

MAX_ENTRIES = 5000
MAX_BYTES = 512 * 1024**2
MAX_SNAPSHOT = 4 * 1024**2


def inspect(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError(f"Link or reparse point in output: {path.name!r}")
    return info


def raise_walk_error(error):
    raise error


def snapshot(root):
    try:
        info = inspect(root)
    except FileNotFoundError:
        return {}
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("Output root is not a directory.")
    found = {}
    total = seen = 0
    for parent, directories, files in os.walk(root, onerror=raise_walk_error):
        for name in directories + files:
            seen += 1
            if seen > MAX_ENTRIES:
                raise ValueError("Too many entries; choose a narrower output directory.")
            path = Path(parent) / name
            info = inspect(path)
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(f"Not a regular output file: {name!r}")
            digest = sha256()
            with path.open("rb") as stream:
                while block := stream.read(128 * 1024):
                    total += len(block)
                    if total > MAX_BYTES:
                        raise ValueError("Output exceeds 512 MiB; choose a narrower directory.")
                    digest.update(block)
            found[path.relative_to(root).as_posix()] = digest.hexdigest()
    return found


def emit(obj):
    print(json.dumps(obj, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("snapshot").add_argument("output", type=Path)
    check = actions.add_parser("check")
    check.add_argument("output", type=Path)
    check.add_argument("before", type=Path)
    check.add_argument("--exit-code", type=int, required=True, help="Observed build exit code")
    args = parser.parse_args(argv)
    try:
        if args.action == "snapshot":
            emit({"schema": 1, "files": snapshot(args.output)})
            return 0
        with args.before.open("rb") as stream:
            raw = stream.read(MAX_SNAPSHOT + 1)
        if len(raw) > MAX_SNAPSHOT:
            raise ValueError("Snapshot is too large.")
        data = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("files"), dict):
            raise ValueError("Expected a version 1 snapshot.")
        before = data["files"]
        after = snapshot(args.output)
        added, removed = sorted(after.keys() - before.keys()), sorted(before.keys() - after.keys())
        changed = sorted(key for key in before.keys() & after.keys() if before[key] != after[key])
        violation = args.exit_code != 0 and bool(added or removed or changed)
        emit({"added": added, "removed": removed, "changed": changed,
              "buildExitCode": args.exit_code, "failedBuildChangedOutput": violation})
        return int(violation)
    except (OSError, ValueError, RecursionError) as error:
        print(f"Cannot compare build output: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
