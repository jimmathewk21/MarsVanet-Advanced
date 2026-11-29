"""Print stable status and report fingerprints for the two Stage 1 modes."""
import hashlib
import json

from backend.core.engine import SimEngine


def main():
    for mode in ('legacy', 'adaptive'):
        sim = SimEngine(seed=14, mobility_model='legacy' if mode == 'legacy' else 'lane_v2')
        if mode == 'adaptive':
            sim.set_config({'trust_mode': mode})
        sim.set_scenario('combined')
        for _ in range(600):
            sim.step(.1)
        for name, data in [('status', sim.status()), ('report', sim.simulation_report())]:
            print(mode, name, hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest())


if __name__ == "__main__":
    main()
