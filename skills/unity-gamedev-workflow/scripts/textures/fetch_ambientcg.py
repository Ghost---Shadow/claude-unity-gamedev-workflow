#!/usr/bin/env python3
"""
fetch_ambientcg.py <outdir> <AssetId> [<AssetId> ...] [--res 1K]
Downloads ambientCG material sets (CC0, https://ambientcg.com) as <AssetId>_<res>-JPG.zip, each into its own folder
under <outdir>, unpacks only the image files, and prints a line per set for the project's texture ledger: the id, the address
it came from, the zip's size and SHA-256, and the date. Needs: Python 3.8+ and network. Every outside texture gets a ledger row (source, licence, date, SHA-256).
Run with python -I: the unpacked files are someone else's.
"""
import argparse
import datetime
import hashlib
import os
import sys
import urllib.request
import zipfile

IMAGES = (".jpg", ".jpeg", ".png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("outdir")
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--res", default="1K")
    args = parser.parse_args()
    today = datetime.date.today().isoformat()
    for asset in args.ids:
        folder = os.path.join(args.outdir, asset)
        os.makedirs(folder, exist_ok=True)
        name = f"{asset}_{args.res}-JPG.zip"
        url = "https://ambientcg.com/get?file=" + name
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            request = urllib.request.Request(url, headers={"User-Agent": "texture-fetch"})
            with urllib.request.urlopen(request, timeout=180) as response, open(path, "wb") as f:
                while True:
                    block = response.read(1 << 20)
                    if not block:
                        break
                    f.write(block)
        with open(path, "rb") as f:
            data = f.read()
        digest = hashlib.sha256(data).hexdigest()
        kept = []
        with zipfile.ZipFile(path) as z:
            for member in z.infolist():
                base = os.path.basename(member.filename)
                # Images only, flat into the set's own folder: no paths from the archive are trusted.
                if member.is_dir() or base != member.filename or not base.lower().endswith(IMAGES):
                    continue
                with z.open(member) as src, open(os.path.join(folder, base), "wb") as dst:
                    dst.write(src.read())
                kept.append(base)
        print(f"{asset} | {url} | {len(data)} bytes | sha256 {digest} | {today} | {', '.join(sorted(kept))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
