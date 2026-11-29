"""Filesystem locations for source-based research workflows."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINES = ROOT / 'research' / 'baselines'
ARCHIVED_STUDIES = ROOT / 'research' / 'archived_studies'


def baselines_at(root):
    root = Path(root)
    candidate = root / 'research' / 'baselines'
    return candidate if root == ROOT or candidate.is_dir() else root


def benchmarks_at(root):
    root = Path(root)
    candidate = root / 'research' / 'benchmarks'
    return candidate if root == ROOT or candidate.is_dir() else root / 'benchmark'
