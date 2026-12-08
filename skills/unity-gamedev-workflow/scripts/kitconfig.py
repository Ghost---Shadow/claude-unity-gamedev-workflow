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


def config_path():
    _file_values()
    return _CACHE.get("path")


def find_unity_project(repo_root=None):
    """The Unity project folder: KIT_PROJECT_DIR / UNITY_PROJECT if set, else the first folder under the repo root
    (or the root itself) that holds ProjectSettings/ProjectVersion.txt. Returns an absolute path or None."""
    root = os.path.abspath(repo_root or os.getcwd())
    explicit = get("UNITY_PROJECT") or get("KIT_PROJECT_DIR")
    if explicit:
        return explicit if os.path.isabs(explicit) else os.path.abspath(os.path.join(root, explicit))
    if os.path.isfile(os.path.join(root, "ProjectSettings", "ProjectVersion.txt")):
        return root
    try:
        for name in sorted(os.listdir(root)):
            if os.path.isfile(os.path.join(root, name, "ProjectSettings", "ProjectVersion.txt")):
                return os.path.join(root, name)
    except OSError:
        pass
    return None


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
