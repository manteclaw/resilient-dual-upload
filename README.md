# resilient-dual-upload

Upload a file or directory to **two independent targets** — Storj and
Pinata/IPFS — with the failure modes handled first.

One copy of anything is a plan to lose it. Two copies on one provider is
barely better. This is a small single-shot uploader built around the lessons
of a real workspace wipe and recovery: check the disk before you start,
hash before you upload, and never pay for a second upload of something the
target already has.

## What it does, in order

1. **Disk pre-check** — aborts if the filesystem has under 500 MB free
   (archiving a directory needs scratch space; running out mid-tar is how
   uploads corrupt).
2. **Auto-tarball** — a directory is packed into a `.tar.gz` first; a file
   uploads as-is.
3. **SHA-256 dedupe hash** — the (truncated) content hash is recorded in
   the Pinata metadata and used for the already-uploaded check.
4. **Skip-if-exists, per target** — Storj is listed for the remote name,
   Pinata's pin list is searched for the hash; a target that already holds
   the file is skipped instead of re-uploaded.
5. **Per-target results summary** — `N/M uploads succeeded`, exit 0 if at
   least one target succeeded.

## Quick start

Prerequisites, stated up front: this shells out to other tools, so you need
the [`uplink`](https://docs.storj.io/learn/concepts/uplink-cli) CLI (Storj)
and `curl` on PATH, and an account on each target you use.

```bash
export STORJ_BUCKET=your-bucket-name
export PINATA_JWT=your-pinata-jwt        # only needed for the pinata target

python3 resilient-upload.py ./deliverable.zip
python3 resilient-upload.py ./project-dir                 # tarballed first
python3 resilient-upload.py ./file.zip --targets storj    # one target only
python3 resilient-upload.py ./file.zip --no-skip-existing # force re-upload
```

## Configuration

Environment only — see `.env.example`. Nothing is hardcoded.

| Variable | Used by | Notes |
|---|---|---|
| `STORJ_BUCKET` | storj target | Your bucket name. Required if `storj` is among `--targets`; the script exits with a clear error if it's missing. |
| `PINATA_JWT` | pinata target | Your Pinata JWT. Without it the pinata target reports itself unavailable and counts as failed. |

`--targets` is a comma-separated list (`storj,pinata` by default).
`--skip-existing` is on by default; pass `--no-skip-existing` to force a
re-upload.

## Limits

- Single-shot, not a sync or backup daemon: it uploads what you point it
  at, once. For scheduled workspace backup/sync you want a different tool.
- The dedupe hash is the first 16 hex chars of the SHA-256 — fine for
  skip-checks against your own uploads, not a content-addressing scheme.
- The Storj existence check matches on the remote name; the Pinata check
  matches the hash against pin hashes and metadata names. Renamed files
  can defeat the name check — the hash in the metadata is the backstop.
- Exit code is 0 when *any* target succeeded: partial success is reported
  in the summary, so read it before assuming both copies exist.
- Stdlib-only Python 3; external CLIs (`uplink`, `curl`, `tar`, `df`)
  do the actual transport.

## License

MIT — see `LICENSE`.

---
<!-- manteclaw-funnel -->
**More from Manteclaw:** free MCP server with 100 tools (no API key) — add `https://manteclaw-mcp-lite.fly.dev/mcp` to your MCP client. Paid per-call x402 APIs (signed receipts, five chains): https://manteclaw-x402.fly.dev/ · Offline dev-tool bundles: [Protocol Dev Toolkit](https://payhip.com/b/ek1vQ) and more at https://payhip.com/Manteclaw
