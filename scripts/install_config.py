"""Inspect known Auto-Enter locations and initialize one checkout's private presets."""

import argparse
import filecmp
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "config.local.json"
SYSTEM_APPS = Path("/Applications")
APP_NAMES = ("抢车助手", "AutoEnterApp")
PRESETS = (".auto_enter_config.json", "config.local.json")


def discover(extra):
    home = Path.home()
    roots = [ROOT, home / "QiangChe", home / "Downloads" / "QiangChe"]
    if extra:
        if not extra.is_dir():
            raise ValueError("Legacy directory does not exist.")
        roots.append(extra.resolve())
    files = []
    def collect(path):
        if path.exists() and path not in files:
            files.append(path)

    collect(home / PRESETS[0])
    for directory in dict.fromkeys(roots):
        for name in PRESETS:
            if directory / name != LOCAL:
                collect(directory / name)
        if directory != ROOT or not (directory / ".git").exists():
            collect(directory / "auto_enter.py")
            collect(directory / "macOS_App_Source")
        for name in APP_NAMES:
            collect(directory / (name + ".app"))
    for directory in (home / "Downloads", home / "Applications", SYSTEM_APPS):
        for name in APP_NAMES:
            collect(directory / (name + ".app"))
    collect(home / "Downloads" / "auto_enter.py")
    return files


def active_processes():
    # Only emit a count. Process arguments can include personal targets.
    def processes(field):
        result = subprocess.run(["ps", "-axww", "-o", "pid=", "-o", field + "="],
                                check=True, capture_output=True, text=True)
        rows = (line.split(None, 1) for line in result.stdout.splitlines())
        return {row[0]: row[1] for row in rows if len(row) == 2}

    executables = processes("comm")
    commands = processes("command")
    count = 0
    for pid, executable in executables.items():
        name = Path(executable).name
        if name in APP_NAMES:
            count += 1
        elif re.fullmatch(r"python(?:w|3(?:\.\d+)*)?", name, re.I):
            command = commands.get(pid, "")
            if not re.search(r"\s-(?:c|m)\s", command) and re.search(r"(?:^|[/\s])auto_enter\.py(?:\s|$)", command):
                count += 1
    return count


def read_presets(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Select a regular local preset file.")
    raw = path.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict) or any(type(data.get(k, 100)) is not int for k in ("default", "dynamic", "home", "work")):
        raise ValueError("Invalid presets. Check the private file locally.")
    return raw


def single_default(raw):
    data = json.loads(raw)
    home = data.pop("home", None)
    data.pop("work", None)
    if home is not None:
        data.setdefault("default", home)
    return data


def copy_verified(source, target):
    shutil.copy2(source, target)
    if not filecmp.cmp(source, target, shallow=False):
        raise ValueError("Legacy backup verification failed.")
    return target


def backup(files):
    base = Path.home() / ".auto-enter" / "backups"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest = Path(tempfile.mkdtemp(prefix="migration-", dir=base))
    # Identical basenames from separate installations stay separate.
    manifest = {}
    for index, source in enumerate(files):
        target = dest / str(index) / source.name
        target.parent.mkdir(mode=0o700)
        if source.is_symlink():
            raise ValueError("Inspect the legacy symlink before migrating.")
        if source.is_dir():
            shutil.copytree(source, target, symlinks=True, copy_function=copy_verified)
        else:
            copy_verified(source, target)
        manifest[str(target.relative_to(dest))] = str(source)
    (dest / "locations.json").write_text(json.dumps(manifest, indent=2))
    print("Verified file copies. Private backup: ~/.auto-enter/backups/" + dest.name)


def initialize(raw):
    # Publish a complete 0600 file only if the destination is still absent.
    with tempfile.NamedTemporaryFile(dir=ROOT, prefix=".auto-enter-") as tmp:
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, LOCAL)
    if LOCAL.read_bytes() != raw:
        raise ValueError("Installed preset verification failed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for mode in ("check", "init", "migrate"):
        group.add_argument("--" + mode, action="store_true")
    parser.add_argument("--legacy-dir", type=Path, help="An additional known project directory")
    args = parser.parse_args()
    files = discover(args.legacy_dir)
    presets = [p for p in files if p.name in PRESETS]
    running = active_processes()
    print(f"Prior project items: {len(files)}; prior preset files: {len(presets)}; "
          f"active app/CLI processes: {running}; checkout configured: {LOCAL.exists()}")
    if not (args.init or args.migrate):
        return
    if running:
        raise ValueError("Wait for the current timer to finish and quit the app before switching.")
    if args.init and files and not LOCAL.exists():
        raise ValueError("Prior installation detected. Use --migrate to back up and reuse it.")
    if LOCAL.exists():
        current = read_presets(LOCAL)
        if args.migrate and any(single_default(read_presets(p)) != single_default(current) for p in presets):
            raise ValueError("Presets differ. Keep both and select the intended settings locally.")
        print("Existing checkout presets retained.")
        return
    raw = read_presets(ROOT / "config.example.json")
    if args.migrate and files:
        if presets:
            raw = read_presets(presets[0])
            if any(json.loads(read_presets(p)) != json.loads(raw) for p in presets[1:]):
                raise ValueError("Multiple distinct legacy presets found. Select the intended settings locally.")
        backup(files)
        raw = (json.dumps(single_default(raw)) + "\n").encode()
    initialize(raw)
    print("Private checkout presets ready.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        # OS and JSON errors can contain private paths, arguments or input values.
        detail = str(exc) if type(exc) is ValueError else "Check local files, permissions and ps availability."
        raise SystemExit("Setup stopped. " + detail) from None
