"""Compatibility CLI for research.benchmarks.compatibility."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.benchmarks.compatibility import main


if __name__ == "__main__":
    raise SystemExit(main())
