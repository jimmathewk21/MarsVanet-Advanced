"""One-factor capacity and coverage checks plus one combined stress case."""
import json
from unittest.mock import patch

from research.experiments import stage6_pilot as pilot

PROFILES = {
    "benign_capacity": {"rsu_backhaul_mbps": .25},
    "intermittent_coverage": {"rsu_range": 150},
    "combined_pressure": {"rsu_backhaul_mbps": .25, "rsu_range": 150},
}


def configured_engine(base, config):
    class StressSim(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.set_config(config)
            self.rsu_tokens = {rsu["id"]: config.get("rsu_backhaul_mbps", 2.)*125000*.3 for rsu in self.rsus}
    return StressSim


def main():
    results = {}
    for profile, config in PROFILES.items():
        scenario = "combined" if profile == "combined_pressure" else "normal"
        results[profile] = {"config": config, "runs": []}
        for seed in (14, 31):
            with patch.multiple(pilot, SimEngine=configured_engine(pilot.SimEngine, config),
                                CandidateSim=configured_engine(pilot.CandidateSim, config)):
                cells = [pilot.measure(seed, scenario, mode) for mode in ("adaptive", "shadow", "candidate")]
            assert cells[0]["traffic"] == cells[1]["traffic"]
            assert cells[0]["classifications"] == cells[1]["classifications"]
            results[profile]["runs"].extend(cells)
    print(json.dumps(results, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
