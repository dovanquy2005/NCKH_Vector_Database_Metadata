"""Command-line interface (vdb-verify) for validation, novelty proofs, Pilot, and campaigns."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from vdb_verifier.adapters.milvus_adapter import MilvusAdapter
from vdb_verifier.adapters.pgvector_adapter import PgVectorAdapter
from vdb_verifier.adapters.qdrant_adapter import QdrantAdapter
from vdb_verifier.runner.executor import execute_dual_profile_campaign
from vdb_verifier.runner.packager import verify_13_artifacts
from vdb_verifier.scenarios.matrix import load_semantic_profile
from vdb_verifier.validation.corpus_c1_c4 import evaluate_corpora_c1_c4
from vdb_verifier.validation.differential import run_differential_check
from vdb_verifier.validation.mutants import run_8_group_mutation_suite
from vdb_verifier.validation.novelty_cases import run_novelty_positioning_cases

app = typer.Typer(help="VDB Verifier: Consistency & Atomicity Verification CLI for Vector DBMS")
console = Console()


@app.command()
def validate(traces: int = 50) -> None:
    """Run 3-layer Verifier Validation (Differential A/B, C1-C4, 8-Group Mutants)."""
    diff = run_differential_check(num_traces=traces)
    corp = evaluate_corpora_c1_c4()
    mut = run_8_group_mutation_suite()

    table = Table(title="Verifier 3-Layer Validation Summary (RQ2 & RQ3)")
    table.add_column("Layer")
    table.add_column("Metric")
    table.add_column("Result")
    table.add_row("1. Differential A vs B", f"Agreement ({diff.traces_tested} traces)", f"{diff.agreement_rate * 100:.1f}%")
    table.add_row("2. Corpora C1-C4", "FPR / FNR / C4 Acc", f"{corp.fpr * 100:.1f}% / {corp.fnr * 100:.1f}% / {corp.c4_accuracy * 100:.1f}%")
    table.add_row("3. 8-Group Mutants", "Killed / Applicable", f"{mut.killed_mutants}/{mut.applicable_mutants} ({mut.sensitivity * 100:.1f}%)")
    console.print(table)


@app.command()
def novelty() -> None:
    """Run Section 8.2 Novelty Positioning benchmark cases (Table 15)."""
    cases = run_novelty_positioning_cases()
    table = Table(title="Novelty Positioning vs Existing Tools (Section 8.2)")
    table.add_column("Case ID")
    table.add_column("Baseline Tool")
    table.add_column("Our Verdict")
    table.add_column("Verified")
    for c in cases:
        table.add_row(c.case_id, c.baseline_tool, c.our_verdict.value, "YES" if c.our_advantage_verified else "NO")
    console.print(table)


@app.command()
def run(
    sut: str = typer.Option("pgvector", help="Target SUT: pgvector | qdrant | milvus"),
    scenarios: str = typer.Option("S1,S2,S3,S4,S6", help="Comma-separated scenario IDs"),
    seed: int = typer.Option(2026, help="Deterministic Workload_Seed"),
    runs_dir: str = typer.Option("runs", help="Directory for 13-Artifact output"),
) -> None:
    """Execute Dual-Profile Campaign (Profile A + Profile B) and package 13 Artifacts."""
    root = Path(__file__).resolve().parents[3]
    profile_map = {
        "pgvector": root / "profiles" / "pgvector.profile.json",
        "qdrant": root / "profiles" / "qdrant.profile.json",
        "milvus": root / "profiles" / "milvus.profile.json",
    }
    if sut not in profile_map:
        raise typer.BadParameter(f"Unknown SUT '{sut}'. Expected pgvector, qdrant, or milvus.")

    profile = load_semantic_profile(profile_map[sut])
    adapter = (
        PgVectorAdapter()
        if sut == "pgvector"
        else QdrantAdapter()
        if sut == "qdrant"
        else MilvusAdapter()
    )
    adapter.connect()
    try:
        scen_tuple = tuple(s.strip().upper() for s in scenarios.split(",") if s.strip())
        res = execute_dual_profile_campaign(
            adapter=adapter,
            profile=profile,
            scenarios=scen_tuple,
            workload_seed=seed,
            runs_root=runs_dir,
            evidence_snapshots_src=root / "profiles" / "evidence-snapshots",
        )
    finally:
        adapter.close()

    ok, missing = verify_13_artifacts(res.run_dir)
    console.print(f"[bold green]Campaign {res.experiment_id} complete.[/bold green]")
    console.print(f"Artifacts dir: {res.run_dir} (13/13 verified={ok}, missing={missing})")
    console.print(res.conclusion)
