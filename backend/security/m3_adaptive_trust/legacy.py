"""Original Methodology3 scoring and parsing adapter."""
from backend.security._baseline_loader import _load
import sys

consistency = _load('consistency', 'Methodology3/message_consistency.py')
ReputationEngine = _load('reputation', 'Methodology3/reputation_engine.py').ReputationEngine
_previous = sys.modules.get('message_consistency')
try:
    sys.modules['message_consistency'] = consistency
    parse_safety_message = _load('safety', 'Methodology3/safety_messages.py').parse_safety_message
finally:
    if _previous is None:
        sys.modules.pop('message_consistency', None)
    else:
        sys.modules['message_consistency'] = _previous


def reputation_policy(score):
    engine = ReputationEngine()
    engine.get_vehicle('vehicle').score = score
    decision = engine.get_decision('vehicle')
    return decision.rate_limit_kbps, decision.action


def update_reputation(score, streak, consistent, severity, config):
    engine = ReputationEngine(config['reputation_penalty'],
                              config['recovery_gain'], config['recovery_every'])
    vehicle = engine.get_vehicle('vehicle')
    vehicle.score, vehicle.consecutive_valid = score, streak
    decision = engine.update('vehicle', consistent, severity)
    return decision.reputation, vehicle.consecutive_valid


def check_motion(message, previous, config):
    checker = consistency.MessageConsistencyChecker(
        max_speed=config['max_reported_speed_kmh'] / 3.6,
        max_acceleration=config['max_acceleration_mps2'],
        position_tolerance=config['position_tolerance_m'])
    if previous is not None:
        checker.previous_messages[message.vehicle_id] = previous
    return checker.check(message)
