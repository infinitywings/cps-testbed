"""Resumable bounded parts and actual managed-byte reassembly for local RKA."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

from setup.register_factory_source_rka import ROOT, register


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("--project", required=True)
    p.add_argument("--mission", required=True)
    p.add_argument("--title", required=True)
    a = p.parse_args()
    manifest_path = a.manifest.resolve()
    folder = manifest_path.parent
    if not manifest_path.is_relative_to(ROOT / "outputs"):
        raise ValueError("Explicit project output manifest required")
    m = json.loads(manifest_path.read_text())
    archive = (folder / m["archive"]).resolve()
    if not archive.is_relative_to(folder) or archive.is_symlink() or not archive.is_file():
        raise ValueError("Explicit regular local archive required")
    if archive.stat().st_size != m["bytes"] or sha(archive) != m["sha256"] or not m["members_verified"]:
        raise ValueError("Local archive does not match its verified manifest")
    size = 40 * 1024 ** 2
    total = (m["bytes"] + size - 1) // size
    parts = []
    managed_root = Path.home() / ".rka/knowledge-packs" / a.project / "registered-sources"
    with archive.open("rb") as stream:
        for i in range(1, total + 1):
            data = stream.read(size)
            digest = hashlib.sha256(data).hexdigest()
            path = folder / f"part-{i:03d}-of-{total:03d}.bin"
            if path.exists():
                if path.stat().st_size != len(data) or sha(path) != digest:
                    raise ValueError("Preserve mismatching prior split part")
            else:
                with path.open("xb") as out:
                    out.write(data)
            receipt = folder / f"part-{i:03d}-receipt.json"
            if not receipt.exists():
                register(path, a.project, f"{a.title}; REQUIRED part {i}/{total}", a.mission, digest, receipt)
            r = json.loads(receipt.read_text())
            managed = Path(r["artifact"]["filepath"]).resolve()
            if not managed.is_relative_to(managed_root.resolve()):
                raise ValueError("RKA managed source path outside expected project")
            if r["content_hash"] != digest or r["bytes"] != len(data) or not managed.is_file() or sha(managed) != digest:
                raise ValueError("Managed part bytes do not match")
            parts.append({"number": i, "bytes": len(data), "sha256": digest,
                          "source_id": r["source_id"], "managed_path": str(managed)})
            print(json.dumps({"part": i, "required_parts": total, "managed_bytes_verified": True}), flush=True)
    reassembled = folder / "managed_reassembled.zip"
    if not reassembled.exists():
        with reassembled.open("xb") as out:
            for part in parts:
                with Path(part["managed_path"]).open("rb") as incoming:
                    shutil.copyfileobj(incoming, out, length=8 * 1024 ** 2)
    if reassembled.stat().st_size != m["bytes"] or sha(reassembled) != m["sha256"]:
        raise ValueError("Managed reassembly differs from original archive")
    with zipfile.ZipFile(reassembled) as z:
        if z.testzip() is not None or len(z.namelist()) != len(m["members"]):
            raise ValueError("Managed ZIP invalid")
        for item in m["members"]:
            with z.open(item["path"]) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != item["sha256"]:
                    raise ValueError("Managed member differs: " + item["path"])
    report = {"scope": m["scope"], "archive_bytes": m["bytes"], "archive_sha256": m["sha256"],
              "required_parts": total, "all_parts_required": True, "parts": parts,
              "managed_reassembly_and_all_members_verified": True, "member_count": len(m["members"]),
              "members": m["members"], "whole_testbed_qualified": False}
    summary = folder / "rka_reassembly_manifest.json"
    encoded = (json.dumps(report, indent=2) + "\n").encode()
    if summary.exists():
        if summary.read_bytes() != encoded:
            raise ValueError("Prior reassembly manifest differs; preserve it")
    else:
        with summary.open("xb") as stream:
            stream.write(encoded)
    receipt = folder / "reassembly-receipt.json"
    if not receipt.exists():
        register(summary, a.project, a.title + "; VERIFIED reassembly manifest", a.mission, sha(summary), receipt)
    r = json.loads(receipt.read_text())
    if r["content_hash"] != sha(summary):
        raise ValueError("Reassembly manifest registration differs")
    print(json.dumps({"source_id": r["source_id"], "archive_sha256": m["sha256"], "archive_bytes": m["bytes"],
                      "required_parts": total, "member_count": len(m["members"]), "managed_bytes_verified": True}), flush=True)


if __name__ == "__main__":
    main()
