"""Verify a source bundle's exact payload inventory and SHA-256 consistency."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import sys

MANIFEST = "BUNDLE-MANIFEST.json"
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 128 * 1024 * 1024


def pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError("Duplicate manifest key")
        value[key] = item
    return value


def verify(root):
    root = root.resolve(strict=True)
    path = root / MANIFEST
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or path.is_symlink() or info.st_size > MAX_MANIFEST_BYTES:
        raise ValueError("Expected a bounded regular manifest")
    data = json.loads(path.read_text("utf-8"), object_pairs_hook=pairs)
    if set(data) != {"schema_version", "project", "version", "stage", "files"}:
        raise ValueError("Unexpected manifest fields")
    if data["schema_version"] != "context-cut.bundle/v1" or data["project"] != "context-cut" or data["stage"] != "prepared-local-not-submitted":
        raise ValueError("Unsupported bundle metadata")
    if not isinstance(data["version"], str) or not isinstance(data["files"], dict) or not 1 <= len(data["files"]) <= 512:
        raise ValueError("Invalid version/file inventory")
    expected = set()
    total = 0
    for name, entry in data["files"].items():
        relative = PurePosixPath(name)
        if relative.is_absolute() or not relative.parts or ".." in relative.parts or "\\" in name or name == MANIFEST or relative.parts[0] == ".git":
            raise ValueError("Unsafe manifest path")
        if not isinstance(entry, dict) or set(entry) != {"bytes", "sha256"}:
            raise ValueError("Invalid manifest entry")
        if type(entry["bytes"]) is not int or not 0 <= entry["bytes"] <= MAX_FILE_BYTES:
            raise ValueError("Invalid file size")
        digest = entry["sha256"]
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Invalid SHA-256")
        target = root.joinpath(*relative.parts)
        for component in [target, *target.parents]:
            if component == root:
                break
            if component.is_symlink():
                raise ValueError("Symlink in bundle path")
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size != entry["bytes"]:
            raise ValueError(f"File shape/length mismatch: {name}")
        total += info.st_size
        if total > MAX_TOTAL_BYTES:
            raise ValueError("Bundle exceeds its verification budget")
        hasher = hashlib.sha256()
        with target.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                hasher.update(chunk)
        if hasher.hexdigest() != digest:
            raise ValueError(f"Digest mismatch: {name}")
        expected.add(name)

    def walk_error(error):
        raise error

    found = set()
    for directory, directories, filenames in os.walk(root, onerror=walk_error, followlinks=False):
        parent = Path(directory)
        if parent == root:
            directories[:] = [name for name in directories if name != ".git"]
            filenames = [name for name in filenames if name != ".git"]
        for basename in [*directories, *filenames]:
            target = parent / basename
            name = target.relative_to(root).as_posix()
            info = target.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise ValueError(f"Unexpected symlink: {name}")
            if stat.S_ISREG(info.st_mode):
                if name != MANIFEST:
                    found.add(name)
            elif not stat.S_ISDIR(info.st_mode):
                raise ValueError(f"Unexpected special entry: {name}")
    if found != expected:
        raise ValueError(f"Inventory mismatch; missing={sorted(expected-found)}, extra={sorted(found-expected)}")
    return {"status": "BUNDLE_VALID", "files": len(expected), "payload_bytes": total,
            "stage": data["stage"], "authenticity_claim": False}


def main():
    try:
        root = Path(sys.argv[1]) if len(sys.argv) == 2 else Path(__file__).resolve().parents[1]
        if len(sys.argv) > 2:
            raise ValueError("Usage: python3 -I tools/verify_bundle.py [BUNDLE_ROOT]")
        result = verify(root)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError, KeyError, TypeError, UnicodeError) as error:
        print(json.dumps({"status": "BUNDLE_INVALID", "error": str(error)}, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
