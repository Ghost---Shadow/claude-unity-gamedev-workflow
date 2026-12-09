"""Needs: Python 3.8+ and the gcloud CLI signed in with application-default credentials (gcloud auth application-default login).
Resumable upload of one file to Google Drive with gcloud's application-default sign-in (drive.file scope).
Usage: python drive_upload.py <path> <quota-project>. Prints the new file's id. Never prints the token."""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

CHUNK = 32 * 1024 * 1024  # a multiple of 256 KiB, as Drive asks


def token():
    return subprocess.check_output("gcloud auth application-default print-access-token", shell=True, text=True, timeout=60).strip()


def main():
    path, project = sys.argv[1], sys.argv[2]
    size = os.path.getsize(path)
    name = os.path.basename(path)
    head = {"Authorization": "Bearer " + token(), "x-goog-user-project": project}
    start = urllib.request.Request(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,name,size",
        data=json.dumps({"name": name}).encode(), method="POST",
        headers={**head, "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "application/zip", "X-Upload-Content-Length": str(size)})
    with urllib.request.urlopen(start, timeout=60) as r:
        session = r.headers["Location"]
    sent = 0
    with open(path, "rb") as f:
        while sent < size:
            f.seek(sent)
            part = f.read(CHUNK)
            end = sent + len(part) - 1
            put = urllib.request.Request(session, data=part, method="PUT", headers={
                "Content-Length": str(len(part)), "Content-Range": f"bytes {sent}-{end}/{size}"})
            try:
                with urllib.request.urlopen(put, timeout=600) as r:
                    print(json.dumps(json.loads(r.read())), flush=True)
                    return
            except urllib.error.HTTPError as e:
                if e.code != 308:
                    raise
                got = e.headers.get("Range")
                sent = int(got.split("-")[1]) + 1 if got else 0
            print(f"{sent * 100 // size}% ({sent // 1048576} of {size // 1048576} MB)", flush=True)


if __name__ == "__main__":
    main()
