"""Compatibility CLI for research.benchmarks.run_benchmark."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.benchmarks.run_benchmark import main


if __name__ == "__main__":
    raise SystemExit(main())
