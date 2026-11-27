"""13-Artifact Reproducibility Packager (Section 9.3).

Packages every experiment run into runs/<Experiment_ID>/ with all 13 mandatory components:
1. test-manifest.json
2. semantic-profile.json
3. evidence-snapshots/
4. environment.json (incl. #5 container image digests)
6. config_hash (recorded in manifest & environment)
7. schema_data_hash (recorded in manifest)
8. operation_history.jsonl (16-field traces)
9. violations.json (8-field verdict records)
10. minimized_traces/
11. oracle_checker_build.json
12. mutation_report.json
13. seed_scheduler_fault_schedule.json
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any

from vdb_verifier.core.models import SemanticProfile, TraceEntry, VerdictRecord
from vdb_verifier.oracle.delta_debug import save_minimized_trace
from vdb_verifier.validation.mutants import MutationReport


def _git_head() -> str:
    proc = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return proc.stdout.strip() or "unknown"


def package_13_artifacts(
    *,
    run_dir: str | Path,
    experiment_id: str,
    profile: SemanticProfile,
    manifest: dict[str, Any],
    environment: dict[str, Any],
    schema_data_hash: str,
    traces: list[TraceEntry],
    verdicts: list[VerdictRecord],
    minimized_by_verdict: dict[str, list[TraceEntry]],
    mutation_report: MutationReport,
    fault_schedule: dict[str, Any],
    evidence_snapshots_src: str | Path | None = None,
) -> Path:
    """Write all 13 mandatory reproducibility artifacts into run_dir."""
    out = Path(run_dir)
    out.mkdir(parents=True, exist_ok=True)

    # 1, 6, 7: test-manifest.json (with config_hash & schema_data_hash)
    full_manifest = dict(manifest)
    full_manifest["experiment_id"] = experiment_id
    full_manifest["config_hash"] = profile.config_hash()
    full_manifest["schema_data_hash"] = schema_data_hash
    (out / "test-manifest.json").write_text(json.dumps(full_manifest, indent=2), encoding="utf-8")

    # 2: semantic-profile.json
    (out / "semantic-profile.json").write_text(
        profile.model_dump_json(indent=2), encoding="utf-8"
    )

    # 3: evidence-snapshots/
    ev_dir = out / "evidence-snapshots"
    ev_dir.mkdir(parents=True, exist_ok=True)
    if evidence_snapshots_src is not None and Path(evidence_snapshots_src).exists():
        for src_file in Path(evidence_snapshots_src).iterdir():
            if src_file.is_file():
                shutil.copy2(src_file, ev_dir / src_file.name)

    # 4 & 5: environment.json (includes container image digests)
    env_doc = dict(environment)
    env_doc.setdefault("containers", {})
    env_doc["config_hash"] = profile.config_hash()
    (out / "environment.json").write_text(json.dumps(env_doc, indent=2), encoding="utf-8")

    # 8: operation_history.jsonl (16 fields)
    with (out / "operation_history.jsonl").open("w", encoding="utf-8") as f:
        for entry in traces:
            f.write(entry.to_jsonl_line())
            f.write("\n")

    # 9: violations.json (8-field verdict records)
    (out / "violations.json").write_text(
        json.dumps([v.model_dump(mode="json") for v in verdicts], indent=2),
        encoding="utf-8",
    )

    # 10: minimized_traces/
    min_dir = out / "minimized_traces"
    min_dir.mkdir(parents=True, exist_ok=True)
    for vid, subtrace in minimized_by_verdict.items():
        save_minimized_trace(subtrace, min_dir / f"{vid}.jsonl")

    # 11: oracle_checker_build.json
    (out / "oracle_checker_build.json").write_text(
        json.dumps(
            {
                "package": "vdb-verifier",
                "version": "0.1.0",
                "git_commit": _git_head(),
                "models": ["ReferenceModelA_StateMachine", "ReferenceModelB_IntervalConstraint"],
                "checker": "PerKeyLinearizabilityChecker_SoundnessFirst",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # 12: mutation_report.json
    (out / "mutation_report.json").write_text(
        json.dumps(asdict(mutation_report), indent=2), encoding="utf-8"
    )

    # 13: seed_scheduler_fault_schedule.json
    (out / "seed_scheduler_fault_schedule.json").write_text(
        json.dumps(fault_schedule, indent=2), encoding="utf-8"
    )

    return out


def verify_13_artifacts(run_dir: str | Path) -> tuple[bool, list[str]]:
    """Verify that all 13 mandatory reproducibility components exist in run_dir."""
    root = Path(run_dir)
    missing: list[str] = []

    required_files = [
        "test-manifest.json",
        "semantic-profile.json",
        "environment.json",
        "operation_history.jsonl",
        "violations.json",
        "oracle_checker_build.json",
        "mutation_report.json",
        "seed_scheduler_fault_schedule.json",
    ]
    for fname in required_files:
        if not (root / fname).is_file():
            missing.append(fname)

    for dname in ("evidence-snapshots", "minimized_traces"):
        if not (root / dname).is_dir():
            missing.append(f"{dname}/")

    if (root / "test-manifest.json").is_file():
        m = json.loads((root / "test-manifest.json").read_text(encoding="utf-8"))
        if not m.get("config_hash"):
            missing.append("config_hash")
        if not m.get("schema_data_hash"):
            missing.append("schema_data_hash")

    if (root / "environment.json").is_file():
        e = json.loads((root / "environment.json").read_text(encoding="utf-8"))
        if "containers" not in e:
            missing.append("container_image_digests")

    return len(missing) == 0, missing
