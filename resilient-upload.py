#!/usr/bin/env python3
"""
Resilient dual-target upload — Storj + Pinata/IPFS, with the failure modes
handled first: disk-space pre-check, SHA-256 dedupe hash, auto-tarballing of
directories, and skip-if-already-uploaded checks on both targets before
spending a second upload.

Usage:
    export STORJ_BUCKET=your-bucket-name
    export PINATA_JWT=your-pinata-jwt
    python3 resilient-upload.py <file-or-dir> [--targets storj,pinata]
                                              [--no-skip-existing]

Prerequisites: the `uplink` CLI (Storj) and `curl` on PATH, plus an account
on each target you use. Configuration is environment-only — no bucket names
or tokens are hardcoded here.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def storj_bucket() -> str:
    """The Storj bucket comes from the environment, never from source."""
    bucket = os.environ.get("STORJ_BUCKET", "").strip()
    if not bucket:
        print("🔴 STORJ_BUCKET is not set — export your bucket name first (see .env.example).")
        sys.exit(2)
    return bucket


def check_disk(min_free_mb=500):
    r = subprocess.run("df -m / | tail -1 | awk '{print $4}'", shell=True, capture_output=True, text=True)
    try:
        avail = int(r.stdout.strip())
        if avail < min_free_mb:
            print(f"🔴 Disk only has {avail}MB free. Need {min_free_mb}MB. Aborting.")
            sys.exit(1)
        print(f"🟢 Disk: {avail}MB available")
    except ValueError:
        print("⚪ Disk check failed")


def get_hash(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()[:16]


def check_existing_storj(bucket, remote_name):
    r = subprocess.run(["uplink", "ls", f"sj://{bucket}/{remote_name}"], capture_output=True, text=True)
    return r.returncode == 0 and remote_name in r.stdout


def check_existing_pinata(file_hash):
    jwt = os.environ.get("PINATA_JWT", "")
    if not jwt:
        return False
    r = subprocess.run([
        "curl", "-s", "-X", "GET", "https://api.pinata.cloud/data/pinList?status=pinned",
        "-H", f"Authorization: Bearer {jwt}"
    ], capture_output=True, text=True)
    try:
        data = json.loads(r.stdout)
        for item in data.get("rows", []):
            if file_hash in item.get("ipfs_pin_hash", "") or file_hash in item.get("metadata", {}).get("name", ""):
                return True
    except json.JSONDecodeError:
        pass
    return False


def archive_if_needed(path):
    p = Path(path)
    if p.is_file():
        return str(p), p.name
    fd, tmp = tempfile.mkstemp(suffix=".tar.gz")
    os.close(fd)
    print(f"📦 Archiving {path} → {tmp}...")
    r = subprocess.run(["tar", "czf", tmp, "-C", str(p.parent), str(p.name)], capture_output=True)
    if r.returncode != 0:
        print(f"🔴 Tar failed: {r.stderr.decode()[:200]}")
        sys.exit(1)
    return tmp, p.name + ".tar.gz"


def upload_storj(bucket, local_path, remote_name, skip_if_exists=True):
    if skip_if_exists and check_existing_storj(bucket, remote_name):
        print(f"☁️  Storj: {remote_name} already exists — skipping")
        return True
    print(f"☁️  Storj: {remote_name}...")
    r = subprocess.run(["uplink", "cp", local_path, f"sj://{bucket}/{remote_name}"], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"🔴 Storj failed: {r.stderr[:200]}")
        return False
    print(f"✅ Storj: sj://{bucket}/{remote_name}")
    return True


def upload_pinata(local_path, remote_name, file_hash, skip_if_exists=True):
    jwt = os.environ.get("PINATA_JWT", "")
    if not jwt:
        print("⚪ Pinata: no PINATA_JWT in env")
        return False
    if skip_if_exists and check_existing_pinata(file_hash):
        print(f"📌 Pinata: hash {file_hash} already pinned — skipping")
        return True
    print(f"📌 Pinata: {remote_name}...")
    r = subprocess.run([
        "curl", "-s", "-X", "POST", "https://api.pinata.cloud/pinning/pinFileToIPFS",
        "-H", f"Authorization: Bearer {jwt}",
        "-F", f"file=@{local_path}",
        "-F", f"pinataMetadata={json.dumps({'name': remote_name, 'keyvalues': {'hash': file_hash}})}"
    ], capture_output=True, text=True)
    try:
        data = json.loads(r.stdout)
        if "IpfsHash" in data:
            print(f"✅ Pinata: https://gateway.pinata.cloud/ipfs/{data['IpfsHash']}")
            return True
        print(f"🔴 Pinata error: {data.get('error', r.stdout[:200])}")
        return False
    except json.JSONDecodeError:
        print(f"🔴 Pinata failed: {r.stdout[:200]}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Resilient upload to Storj + Pinata")
    parser.add_argument("path", help="File or directory to upload")
    parser.add_argument("--targets", default="storj,pinata", help="Comma-separated: storj,pinata")
    parser.add_argument("--skip-existing", action=argparse.BooleanOptionalAction, default=True,
                        help="Skip targets that already hold the file (default: on; --no-skip-existing to force re-upload)")
    args = parser.parse_args()

    targets = [t.strip() for t in args.targets.split(",")]
    bucket = storj_bucket() if "storj" in targets else None

    check_disk()
    local_path, remote_name = archive_if_needed(args.path)
    file_hash = get_hash(local_path)

    results = {}
    if "storj" in targets:
        results["storj"] = upload_storj(bucket, local_path, remote_name, args.skip_existing)
    if "pinata" in targets:
        results["pinata"] = upload_pinata(local_path, remote_name, file_hash, args.skip_existing)

    if local_path != args.path and os.path.exists(local_path):
        os.remove(local_path)

    ok = sum(1 for v in results.values() if v)
    print(f"\n📊 Results: {ok}/{len(results)} uploads succeeded")
    sys.exit(0 if ok > 0 else 1)


if __name__ == "__main__":
    main()
