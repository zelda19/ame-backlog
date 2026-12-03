"""Read only Steam library metadata and known app manifests on demand (Linux)."""

import os
import re
import stat
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from srctools.keyvalues import Keyvalues
from srctools.tokenizer import Token, Tokenizer, TokenSyntaxError

from .steam import app_id

DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
LIMIT = 2 * 1024 * 1024
MAX_EXTRA = 12


def safe_path(text: str) -> Path:
    path = Path(text)
    if (not 1 <= len(text) <= 4096 or not path.is_absolute() or path.anchor != "/"
            or path == Path("/") or ".." in path.parts or not text.isprintable()):
        raise ValueError("Use absolute library paths without control characters or parent traversal.")
    return path


def additional_roots(text: str) -> tuple[Path, ...]:
    rows = [line.strip() for line in text.split("\n") if line.strip()]
    if len(rows) > MAX_EXTRA:
        raise ValueError(f"Enter no more than {MAX_EXTRA} additional library roots.")
    return tuple(dict.fromkeys(safe_path(row) for row in rows))


@contextmanager
def directory(name, parent=None):
    fd = os.open(name, DIR_FLAGS, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def read_block(fd: int, filename: str, section: str) -> dict:
    info = os.stat(filename, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(filename, flags, dir_fd=fd), "rb") as file:
        before = os.fstat(file.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > LIMIT:
            raise ValueError
        raw = file.read(LIMIT + 1)
        after = os.fstat(file.fileno())
    if (len(raw) > LIMIT or len(raw) != before.st_size
            or (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns)
            or b"\0" in raw):
        raise ValueError
    text = raw.decode("utf-8-sig")
    depth = 0
    for token, _ in Tokenizer(text, string_bracket=True):
        if token is Token.PROP_FLAG:
            raise ValueError
        if token is Token.BRACE_OPEN:
            depth += 1
            if depth > 8:
                raise ValueError
        elif token is Token.BRACE_CLOSE:
            depth -= 1
            if depth < 0:
                raise ValueError
    tree = Keyvalues.parse(text, newline_values=False)

    def mapping(node):
        result = {}
        for child in node:
            if child.name in result or child.name.startswith("#"):
                raise ValueError
            result[child.name] = mapping(child) if child.has_children() else child.value
        return result

    roots = mapping(tree)
    if set(roots) != {section} or not isinstance(roots[section], dict) or not roots[section]:
        raise ValueError
    return roots[section]


READ_ERRORS = (OSError, ValueError, TokenSyntaxError, RuntimeError)


def library_paths(fd):
    paths = set()
    for index, entry in read_block(fd, "libraryfolders.vdf", "libraryfolders").items():
        if not re.fullmatch(r"0|[1-9][0-9]{0,8}", index):
            raise ValueError
        if isinstance(entry, dict):
            apps = entry.get("apps", {})
            if (not isinstance(apps, dict) or any(
                    not re.fullmatch(r"[1-9][0-9]{0,9}", key) or not app_id(int(key))
                    or not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,20}", value)
                    for key, value in apps.items())):
                raise ValueError
            entry = entry.get("path")
        if not isinstance(entry, str) or (path := safe_path(entry)) in paths:
            raise ValueError
        paths.add(path)
    return paths


@dataclass
class Detection:
    paths: dict[int, str] = field(default_factory=dict)
    accessible: int = 0
    unavailable: int = 0
    invalid: int = 0
    unapproved: tuple[Path, ...] = ()


def scan_installs(home: Path, additional: tuple[Path, ...], appids: tuple[int, ...]) -> Detection:
    result = Detection()
    explicit = set(additional)
    roots = (
        home / ".local/share/Steam", home / ".steam/steam", home / ".steam/root",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        *additional,
    )
    resolved, approved, declared = set(), set(roots), set()
    for root in dict.fromkeys(roots):
        try:
            actual = safe_path(str(root.resolve(strict=True)))
            if root not in explicit and not actual.is_relative_to(home):
                declared.add(actual)
                result.unavailable += 1
                continue
            approved.add(actual)
            if actual in resolved:
                continue
            with directory(actual) as base, directory("steamapps", base) as fd:
                resolved.add(actual)
                result.accessible += 1
                try:
                    declared.update(library_paths(fd))
                except FileNotFoundError:
                    pass  # An additional root need not have a library index.
                except READ_ERRORS:
                    result.invalid += 1
                for appid in appids:
                    if not app_id(appid):
                        continue
                    try:
                        manifest = read_block(fd, f"appmanifest_{appid}.acf", "appstate")
                        folder = manifest.get("installdir")
                        if (manifest.get("appid") != str(appid) or not isinstance(folder, str)
                                or not 1 <= len(folder) <= 255 or not folder.isprintable()
                                or folder in (".", "..") or "/" in folder or "\\" in folder):
                            raise ValueError
                        if manifest.get("stateflags") != "4":
                            continue  # Not a completed, fully installed state.
                        with directory("common", fd) as common, directory(folder, common):
                            result.paths.setdefault(appid, str(actual / "steamapps" / "common" / folder))
                    except FileNotFoundError:
                        pass
                    except READ_ERRORS:
                        result.invalid += 1
        except READ_ERRORS:
            result.unavailable += 1
    result.unapproved = tuple(sorted(declared - approved))
    return result
