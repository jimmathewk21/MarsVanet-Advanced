"""Compatibility exports for the original combined policy adapter."""
from .m2_traffic.detector import Med2Config, detector_config, md
from .m3_adaptive_trust.legacy import (
    ReputationEngine, check_motion, consistency, parse_safety_message,
    reputation_policy, update_reputation,
)

__all__ = [
    'Med2Config', 'detector_config', 'md', 'ReputationEngine', 'check_motion',
    'consistency', 'parse_safety_message', 'reputation_policy', 'update_reputation',
]
