#!/usr/bin/env python3
"""One place for every setting the kit's scripts read (no machine paths, no project names live in the scripts).

Lookup order for a key such as UNITY_EXE:
  1. the environment variable of that name,
  2. a JSON file `kit.config.json` (key = the same name, any case), found from $KIT_CONFIG, else by walking up from the
     current directory, else from this file's directory,
  3. the default the caller passes (often None: the script then says what to set).

    python tools/kitconfig.py get UNITY_EXE [default]     print one value (empty line when unset), for shell scripts
    python tools/kitconfig.py show                        every key found in the environment and the config file

From Python:  import kitconfig;  kitconfig.get("KIT_WORKERS", "2");  kitconfig.get_int("KIT_HEAVY_MIN_FREE_MB", 1500)
A script that lives in a sub-folder finds this module with kitconfig_path() below (copy the 4-line snippet in its header).
"""
import json
import os
import shutil
import sys

_CACHE = {}


def _find_file():
    explicit = os.environ.get("KIT_CONFIG")
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    for start in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        d = os.path.abspath(start)
        while True:
            p = os.path.join(d, "kit.config.json")
            if os.path.isfile(p):
                return p
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    return None


def _file_values():
    if "file" not in _CACHE:
        values = {}
        path = _find_file()
        if path:
            try:
                with open(path, encoding="utf-8-sig") as f:
                    raw = json.load(f)
                values = {str(k).upper(): v for k, v in raw.items() if not str(k).startswith("_")}
            except (OSError, ValueError) as e:
                print("kitconfig: cannot read %s: %s" % (path, e), file=sys.stderr)
        _CACHE["file"] = values
        _CACHE["path"] = path
    return _CACHE["file"]


def get(key, default=None):
    """The value of `key` (env first, then kit.config.json), else `default`. Always a string or the default."""
    v = os.environ.get(key)
    if v not in (None, ""):
        return v
    v = _file_values().get(key.upper())
    if v not in (None, ""):
        return str(v)
    return default


def get_int(key, default):
    try:
        return int(get(key, default))
    except (TypeError, ValueError):
        return int(default)


def get_float(key, default):
    try:
        return float(get(key, default))
    except (TypeError, ValueError):
        return float(default)


_DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def work_days(default="monday"):
    """The user's working days as weekday numbers (Monday = 0), from KIT_WORK_DAY: one or more day names ("tuesday", "tue,wed")
    or numbers (0-6, Monday = 0), comma-separated. "none" or "off" is no day. Unreadable values fall back to the default. The week-start
    checklist is shown on the first of these days, and the burn-down counts only these days as working days (others are overtime)."""
    raw = get("KIT_WORK_DAY", default) or default
    if raw.strip().lower() in ("none", "off", "no"):
        return ()
    days = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip().lower()
        if not part:
            continue
        if part.isdigit() and 0 <= int(part) <= 6:
            days.append(int(part))
        elif part[:3] in _DAYS:
            days.append(_DAYS[part[:3]])
    if not days:  # unreadable: the default's own days
        days = [_DAYS[d.strip().lower()[:3]] for d in default.split(",") if d.strip().lower()[:3] in _DAYS]
    return tuple(sorted(set(days)))


def config_path():
    _file_values()
    return _CACHE.get("path")


def find_unity_project(repo_root=None, up=False):
    """The Unity project folder: UNITY_PROJECT / KIT_PROJECT_DIR if set, else the first folder under the repo root (or the root
    itself) that holds ProjectSettings/ProjectVersion.txt; with up=True also each parent folder in turn. Absolute path or None."""
    root = os.path.abspath(repo_root or os.getcwd())
    explicit = get("UNITY_PROJECT") or get("KIT_PROJECT_DIR")
    if explicit:
        return explicit if os.path.isabs(explicit) else os.path.abspath(os.path.join(root, explicit))
    while True:
        if os.path.isfile(os.path.join(root, "ProjectSettings", "ProjectVersion.txt")):
            return root
        try:
            for name in sorted(os.listdir(root)):
                if os.path.isfile(os.path.join(root, name, "ProjectSettings", "ProjectVersion.txt")):
                    return os.path.join(root, name)
        except OSError:
            pass
        parent = os.path.dirname(root)
        if not up or parent == root:
            return None
        root = parent


def get_list(key, default=None, sep=";"):
    """A `sep`-separated setting as a list of non-empty strings (the default's entries when unset)."""
    raw = get(key, default)
    return [p.strip() for p in raw.split(sep) if p.strip()] if raw else []


def blender_exe():
    """KIT_BLENDER_EXE, else `blender` on PATH, else Blender's usual Windows install path (a launcher then fails loudly if absent)."""
    return (get("KIT_BLENDER_EXE") or shutil.which("blender")
            or (r"C:\Program Files\Blender Foundation\Blender\blender.exe" if os.name == "nt" else "blender"))


def code_root(repo_root=None):
    """The first folder of KIT_CODE_ROOTS (relative ones from the repo root), else <Unity project>/Assets/Scripts when it exists,
    else <Unity project>/Assets, else the working directory. For the single-folder audits (dupes, near_dupes, find_strings)."""
    root = os.path.abspath(repo_root or os.getcwd())
    roots = get_list("KIT_CODE_ROOTS")
    if roots:
        return roots[0] if os.path.isabs(roots[0]) else os.path.abspath(os.path.join(root, roots[0]))
    project = find_unity_project(root)
    if project:
        for rel in ("Assets/Scripts", "Assets"):
            if os.path.isdir(os.path.join(project, *rel.split("/"))):
                return os.path.join(project, *rel.split("/"))
    return root


def need_unity_project(repo_root=None, up=False):
    """find_unity_project, or exit with the message saying what to set."""
    project = find_unity_project(repo_root, up)
    if not project:
        sys.exit("No Unity project found: set UNITY_PROJECT to the folder that holds Assets and ProjectSettings.")
    return project


def main(argv):
    if len(argv) >= 3 and argv[1] == "get":
        v = get(argv[2], argv[3] if len(argv) > 3 else "")
        print(v if v is not None else "")
        return 0
    if len(argv) >= 2 and argv[1] == "show":
        print("config file: %s" % (config_path() or "(none)"))
        for k, v in sorted(_file_values().items()):
            print("  file  %s = %s" % (k, v))
        for k, v in sorted(os.environ.items()):
            if k.startswith("KIT_") or k in ("UNITY_EXE", "UNITY_PROJECT"):
                print("  env   %s = %s" % (k, v))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
