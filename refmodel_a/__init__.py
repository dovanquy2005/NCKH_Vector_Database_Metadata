"""Reference Model A (refmodel_a) — fast offline semantic reference model."""
from __future__ import annotations

from .evaluate import cosine_dist, eval_filter, evaluate_bundle, evaluate_get, evaluate_search
from .graph import build_edges, compute_must_may
from .io_utils import Bundle, BundleValidationError, load_bundle, write_output
from .solver import compute_admissible

__all__ = [
    "Bundle",
    "BundleValidationError",
    "build_edges",
    "compute_admissible",
    "compute_must_may",
    "cosine_dist",
    "eval_filter",
    "evaluate_bundle",
    "evaluate_get",
    "evaluate_search",
    "load_bundle",
    "write_output",
]
