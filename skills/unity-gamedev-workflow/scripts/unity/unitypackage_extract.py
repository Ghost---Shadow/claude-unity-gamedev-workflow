#!/usr/bin/env python3
"""Takes part of a .unitypackage into the project without Unity's import dialog: the assets whose paths match, and everything
they reference by GUID inside the same package, each with its own .meta (so GUIDs and the package's own links hold).

Needs: Python 3.8+. Reads the .unitypackage (a gzipped tar) itself; Unity is not needed (the editor imports what lands under Assets
at its next refresh).
Why: a multi-GB Asset Store pack where only a part is wanted, and the import dialog's ticks don't follow references. Unity imports what lands under Assets the next time the editor refreshes.

    python unitypackage_extract.py <pack.unitypackage> --list                       every path in it
    python unitypackage_extract.py <pack.unitypackage> --dry-run -i <glob> [-i ...]  what would come, with sizes
    python unitypackage_extract.py <pack.unitypackage> -i <glob> [-i ...] [--into <project folder>]

Globs are fnmatch patterns on the package's paths (Assets/...). Existing files are left alone unless --overwrite.
-x <glob> leaves paths out. --stream takes exactly the matched paths (no references followed) and holds only the small
files in memory, two passes over the package: for a whole 1.8 GB pack on a machine with little free RAM.
"""
import argparse
import fnmatch
import os
import re
import sys
import tarfile

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

GUID = re.compile(rb"guid: ([0-9a-f]{32})")
TEXT = (".prefab", ".mat", ".asset", ".unity", ".controller", ".anim", ".shadergraph", ".shadersubgraph", ".meta",
        ".physicMaterial", ".terrainlayer", ".lighting", ".overrideController", ".mask", ".preset")


def read(pack):
    """{guid: {"path": ..., "asset": bytes or None, "meta": bytes or None}}: the whole package (fine at a few GB, once)."""
    items = {}
    with tarfile.open(pack, "r:gz") as t:
        for m in t:
            if not m.isfile():
                continue
            guid, _, part = m.name.partition("/")
            if part not in ("pathname", "asset", "asset.meta"):
                continue
            entry = items.setdefault(guid, {"path": None, "asset": None, "meta": None})
            data = t.extractfile(m).read()
            if part == "pathname":
                entry["path"] = data.decode("utf-8", "replace").splitlines()[0].strip()
            elif part == "asset":
                entry["asset"] = data
            else:
                entry["meta"] = data
    return {g: e for g, e in items.items() if e["path"]}


def stream_extract(pack, include, exclude, into, overwrite, dry):
    """The matched paths straight to disk, never the whole package in memory. Pass 1 reads every pathname and .meta (small);
    pass 2 writes the assets (an asset can come before its pathname in the tar, hence two passes)."""
    paths, metas = {}, {}
    with tarfile.open(pack, "r:gz") as t:
        for m in t:
            if not m.isfile():
                continue
            guid, _, part = m.name.partition("/")
            if part == "pathname":
                paths[guid] = t.extractfile(m).read().decode("utf-8", "replace").splitlines()[0].strip()
            elif part == "asset.meta":
                metas[guid] = t.extractfile(m).read()
    chosen = {g for g, p in paths.items() if any(fnmatch.fnmatch(p, i) for i in include) and not any(fnmatch.fnmatch(p, x) for x in exclude)}
    has_asset, wrote, kept, size = set(), 0, 0, 0
    with tarfile.open(pack, "r:gz") as t:
        for m in t:
            guid, _, part = m.name.partition("/")
            if not m.isfile() or part != "asset" or guid not in chosen:
                continue
            has_asset.add(guid)
            size += m.size
            dest = os.path.join(into, *paths[guid].split("/"))
            if dry:
                print(f"{m.size:>12}  {paths[guid]}")
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.exists(dest) and not overwrite:
                kept += 1
                continue
            src = t.extractfile(m)
            with open(dest, "wb") as f:
                while True:
                    block = src.read(1 << 22)
                    if not block:
                        break
                    f.write(block)
            wrote += 1
    for g in chosen:
        dest = os.path.join(into, *paths[g].split("/"))
        if g not in has_asset and not dry:
            os.makedirs(dest, exist_ok=True)
        if g in metas and not dry and (overwrite or not os.path.exists(dest + ".meta")):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest + ".meta", "wb") as f:
                f.write(metas[g])
    print(f"{len(chosen)} paths ({len(has_asset)} files, {size / 1e6:.1f} MB); wrote {wrote}, kept {kept} already there, into {os.path.abspath(into)}")


def closure(items, roots):
    want, todo = set(), list(roots)
    while todo:
        g = todo.pop()
        if g in want or g not in items:
            continue
        want.add(g)
        e = items[g]
        for blob, name in ((e["asset"], e["path"]), (e["meta"], e["path"] + ".meta")):
            if blob and name.lower().endswith(TEXT):
                todo.extend(m.decode() for m in GUID.findall(blob) if m.decode() in items)
    # The folders on the way, so their .meta files (and GUIDs) come too.
    folders = {os.path.dirname(items[g]["path"]) for g in want}
    for g, e in items.items():
        if e["asset"] is None and any(f == e["path"] or f.startswith(e["path"] + "/") for f in folders):
            want.add(g)
    return want


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("-i", "--include", action="append", default=[])
    ap.add_argument("-x", "--exclude", action="append", default=[])
    ap.add_argument("--stream", action="store_true")
    ap.add_argument("--into", default=kitconfig.find_unity_project(os.getcwd(), up=True) or os.getcwd(), help="the Unity project folder (default UNITY_PROJECT, else found from the working directory)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # --list first: with --stream it used to extract the whole pack instead (once it wrote 1.27 GB into Assets for a "list").
    if args.list and args.stream:
        args.dry_run, args.include = True, args.include or ["*"]
    if args.stream:
        if not args.include:
            ap.error("give -i <glob>")
        stream_extract(args.pack, args.include, args.exclude, args.into, args.overwrite, args.dry_run)
        return 0
    items = read(args.pack)
    if args.list:
        for e in sorted(items.values(), key=lambda e: e["path"]):
            print(f'{len(e["asset"] or b""):>12}  {e["path"]}')
        return 0
    if not args.include:
        ap.error("give -i <glob> (or --list)")
    roots = [g for g, e in items.items() if any(fnmatch.fnmatch(e["path"], p) for p in args.include)
             and not any(fnmatch.fnmatch(e["path"], x) for x in args.exclude)]
    want = closure(items, roots)
    total = sum(len(items[g]["asset"] or b"") for g in want)
    print(f"{len(roots)} matched, {len(want)} with what they use, {total / 1e6:.1f} MB")
    if args.dry_run:
        for g in sorted(want, key=lambda g: items[g]["path"]):
            print(f'{len(items[g]["asset"] or b""):>12}  {items[g]["path"]}')
        return 0
    wrote = kept = 0
    for g in sorted(want, key=lambda g: items[g]["path"]):
        e = items[g]
        dest = os.path.join(args.into, *e["path"].split("/"))
        if e["asset"] is None:
            os.makedirs(dest, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.exists(dest) and not args.overwrite:
                kept += 1
                continue
            with open(dest, "wb") as f:
                f.write(e["asset"])
            wrote += 1
        if e["meta"] and (args.overwrite or not os.path.exists(dest + ".meta")):
            with open(dest + ".meta", "wb") as f:
                f.write(e["meta"])
    print(f"wrote {wrote} files, kept {kept} already there, into {os.path.abspath(args.into)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
