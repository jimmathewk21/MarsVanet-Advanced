"""Run the bounded Windows portable traffic acceptance scenarios."""

import json
import platform

from scripts.benchmark_stage7f import Replay
from scripts.benchmark_stage7g import replay
from scripts.benchmark_stage7h import checked_traffic


def summary(sim):
    counts = sim.totals
    return dict(
        legitimate=[counts['legitimate_delivered'], counts['legitimate_sent']],
        safety=[sim.safety['delivered'], sim.safety['offered']],
        flood_denied=[counts['attack_sent'] - counts['attack_delivered'], counts['attack_sent']],
        handovers=counts['handovers'], physical_check_failures=counts['invalid_safety'],
        m2_blocks=counts['m2_blocks'],
        policy_drops={reason: sim.reasons[reason]
                      for reason in ('M1_STATIC_DROP', 'M2_TEMP_BLOCK', 'RATE_LIMIT')},
    )


def normal(mode):
    sim = Replay(seed=14, mobility_model='legacy' if mode == 'legacy' else 'lane_v2')
    if mode == 'adaptive':
        sim.set_config({'trust_mode': 'adaptive'})
    sim.set_scenario('normal')
    for _ in range(600):
        sim.step(.1)
    result = summary(sim)
    assert result['legitimate'][1] > 0 and result['safety'][1] > 0
    assert result['handovers'] > 0 and result['flood_denied'] == [0, 0]
    assert result['m2_blocks'] == 0 and not any(result['policy_drops'].values())
    return result


def outage(mode):
    baseline, _, _ = replay(mode, False)
    faulted, outcomes, _ = replay(mode, True)
    assert [state for state, _ in outcomes] == ['restored', 'restored'], outcomes
    assert faulted.status() == baseline.status()
    assert faulted.simulation_report() == baseline.simulation_report()
    assert faulted.safety == baseline.safety
    result = summary(faulted)
    assert result['m2_blocks'] > 0 and result['physical_check_failures'] > 0
    return dict(result, outcomes=outcomes)


def main():
    modes = ('legacy', 'adaptive')
    result = dict(python=platform.python_version(), platform=platform.platform(), seed=14,
                  vehicles=12, rsus=3, ticks=600, tick_seconds=.1)
    result['normal'] = {mode: normal(mode) for mode in modes}
    result['independent_worker_outage'] = {mode: outage(mode) for mode in modes}
    result['grouped_handover'] = {
        mode: {'completed': pair['grouped']['synced'], 'safety': pair['safety'],
               'matched_controller_cpu_s': [pair['baseline']['controller_cpu_s'], pair['grouped']['controller_cpu_s']],
               'worker_cpu_s': pair['grouped']['worker_cpu_s'], 'grouped_wall_s': pair['grouped']['wall_s']}
        for mode, pair in checked_traffic().items()
    }
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
