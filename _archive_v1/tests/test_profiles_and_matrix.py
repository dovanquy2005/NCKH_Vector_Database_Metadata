"""Unit tests for Task 1.5 & 1.6: 3 Semantic Profiles, E01-E22 Manifest, and SUT x P1-P8 Matrix."""

from __future__ import annotations

import json
from pathlib import Path

from vdb_verifier.core.models import ClaimProvenance, PropertyID, SearchProfile, SUTType
from vdb_verifier.scenarios.matrix import (
    build_test_matrix,
    evaluate_applicability,
    load_semantic_profile,
)

PROFILES_DIR = Path(__file__).resolve().parents[1] / "profiles"


def test_evidence_manifest_has_all_22_sources() -> None:
    data = json.loads((PROFILES_DIR / "evidence_manifest.json").read_text(encoding="utf-8"))
    ids = [item["id"] for item in data["evidence"]]
    expected = [f"E{i:02d}" for i in range(1, 23)]
    assert ids == expected


def test_three_semantic_profiles_validate_and_reference_valid_evidence() -> None:
    manifest = json.loads((PROFILES_DIR / "evidence_manifest.json").read_text(encoding="utf-8"))
    valid_eids = {item["id"] for item in manifest["evidence"]}

    files = {
        SUTType.PGVECTOR: ("pgvector.profile.json", 6),
        SUTType.QDRANT: ("qdrant.profile.json", 8),
        SUTType.MILVUS: ("milvus.profile.json", 7),
    }

    for sut, (fname, expected_claims) in files.items():
        profile = load_semantic_profile(PROFILES_DIR / fname)
        assert profile.sut == sut
        assert len(profile.claims) == expected_claims
        assert len(profile.config_hash()) == 64
        for claim in profile.claims:
            for eid in claim.evidence_ids:
                assert eid in valid_eids, f"Unknown evidence id {eid} in {fname}"


def test_applicability_matrix_matches_table_9_rules() -> None:
    # P4 must be N/A on Profile B (ANN) for all 3 SUTs
    for sut in SUTType:
        cell = evaluate_applicability(sut, PropertyID.P4, SearchProfile.PROFILE_B_ANN)
        assert cell.applicable is False
        assert cell.provenance == ClaimProvenance.NOT_APPLICABLE

    # Qdrant P8: V(c) only under ordering=strong + strong read_consistency + wait=true
    qd_weak = evaluate_applicability(
        SUTType.QDRANT, PropertyID.P8, SearchProfile.PROFILE_A_EXACT,
        config={"wait": True, "ordering": "weak", "read_consistency": "1"},
    )
    assert qd_weak.provenance == ClaimProvenance.RESEARCH

    qd_strong = evaluate_applicability(
        SUTType.QDRANT, PropertyID.P8, SearchProfile.PROFILE_A_EXACT,
        config={"wait": True, "ordering": "strong", "read_consistency": "all"},
    )
    assert qd_strong.provenance == ClaimProvenance.VENDOR_CONDITIONAL

    # Milvus P2: N/A when concurrent_upsert_merge=True (MV-05)
    mv_merge = evaluate_applicability(
        SUTType.MILVUS, PropertyID.P2, SearchProfile.PROFILE_A_EXACT,
        config={"concurrent_upsert_merge": True},
    )
    assert mv_merge.applicable is False
    assert mv_merge.provenance == ClaimProvenance.NOT_APPLICABLE

    # Milvus P5: V(c) at Strong/Session, R at Bounded
    assert (
        evaluate_applicability(
            SUTType.MILVUS, PropertyID.P5, SearchProfile.PROFILE_A_EXACT,
            config={"consistency_level": "Strong"},
        ).provenance
        == ClaimProvenance.VENDOR_CONDITIONAL
    )
    assert (
        evaluate_applicability(
            SUTType.MILVUS, PropertyID.P5, SearchProfile.PROFILE_A_EXACT,
            config={"consistency_level": "Bounded"},
        ).provenance
        == ClaimProvenance.RESEARCH
    )


def test_build_test_matrix_filters_na_entries() -> None:
    pg_profile = load_semantic_profile(PROFILES_DIR / "pgvector.profile.json")
    all_cases = build_test_matrix(pg_profile, include_na=True)
    active_cases = build_test_matrix(pg_profile, include_na=False)
    assert len(all_cases) > len(active_cases)
    assert all(c.applicable for c in active_cases)
    assert any(
        c.property_id == PropertyID.P4 and c.search_profile == SearchProfile.PROFILE_B_ANN and not c.applicable
        for c in all_cases
    )
