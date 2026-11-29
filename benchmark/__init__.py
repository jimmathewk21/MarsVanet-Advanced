"""Compatibility import namespace for the relocated benchmark tools."""
from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[1] / 'research' / 'benchmarks')]
