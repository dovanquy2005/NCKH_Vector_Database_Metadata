"""Environment & Evidence Archival Snapshotter (Appendix A, Table A.2).

Captures running Docker container image digests, Python SDK versions, OS/host metadata,
and optionally downloads archival snapshots + SHA-256 hashes for E01-E22.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SDK_PACKAGES = ("psycopg", "pgvector", "qdrant-client", "pymilvus", "pydantic", "numpy", "scipy")


def _safe_pkg_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def inspect_docker_containers(container_names: list[str]) -> dict[str, dict[str, Any]]:
    """Inspect Docker container image tags and immutable RepoDigests."""
    info: dict[str, dict[str, Any]] = {}
    for name in container_names:
        proc = subprocess.run(
            ["docker", "inspect", name],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            info[name] = {"running": False, "error": proc.stderr.strip()}
            continue
        data = json.loads(proc.stdout)[0]
        image_id = data.get("Image")
        image_tag = data.get("Config", {}).get("Image")
        img_proc = subprocess.run(
            ["docker", "image", "inspect", image_id],
            capture_output=True,
            text=True,
            check=False,
        )
        repo_digests: list[str] = []
        if img_proc.returncode == 0:
            repo_digests = json.loads(img_proc.stdout)[0].get("RepoDigests", [])
        info[name] = {
            "running": data.get("State", {}).get("Running", False),
            "image_tag": image_tag,
            "image_id": image_id,
            "repo_digests": repo_digests,
        }
    return info


def capture_environment_json(
    output_path: str | Path,
    containers: list[str] | None = None,
) -> dict[str, Any]:
    """Generate environment.json locking Table A.2 runtime parameters."""
    target_containers = containers or [
        "vdb_pgvector",
        "vdb_qdrant_standalone",
        "vdb_qdrant_node1",
        "vdb_qdrant_node2",
        "vdb_qdrant_node3",
        "vdb_milvus_standalone",
        "vdb_toxiproxy",
    ]
    git_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()

    env_doc: dict[str, Any] = {
        "captured_at_utc": datetime.now(UTC).isoformat(),
        "git_commit": git_commit or None,
        "host": {
            "os": platform.platform(),
            "python_version": platform.python_version(),
            "machine": platform.machine(),
        },
        "sdk_versions": {pkg: _safe_pkg_version(pkg) for pkg in SDK_PACKAGES},
        "containers": inspect_docker_containers(target_containers),
    }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(env_doc, indent=2), encoding="utf-8")
    return env_doc


def archive_evidence_manifest(
    manifest_path: str | Path,
    snapshots_dir: str | Path,
    timeout_sec: float = 15.0,
) -> dict[str, Any]:
    """Download archival snapshots for E01-E22 and record local path + SHA-256."""
    import httpx

    mpath = Path(manifest_path)
    sdir = Path(snapshots_dir)
    sdir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(mpath.read_text(encoding="utf-8"))

    with httpx.Client(follow_redirects=True, timeout=timeout_sec) as client:
        for item in manifest["evidence"]:
            eid = item["id"]
            url = item["url"]
            try:
                resp = client.get(url)
                resp.raise_for_status()
                content = resp.content
                snap_file = sdir / f"{eid}.snapshot.txt"
                snap_file.write_bytes(content)
                item["snapshot_path"] = str(snap_file.as_posix())
                item["sha256"] = hashlib.sha256(content).hexdigest()
            except Exception as exc:  # noqa: BLE001
                item["snapshot_error"] = str(exc)

    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    out_file = root / "runs" / "environment.snapshot.json"
    doc = capture_environment_json(out_file)
    print(f"Captured environment snapshot to {out_file} (commit={doc['git_commit']})")
