"""Adapter for the original Methodology2 detector."""
from backend.security._baseline_loader import _load

md = _load('mobility_detector', 'Methodology2/scripts/mobility_detector.py')
Med2Config = _load('med2_config', 'Methodology2/scripts/med2_config.py').Med2Config


def detector_config(config):
    """Explicit simulation settings, independent of the host's DOS_* env vars."""
    cfg = Med2Config()
    cfg.base_threshold_pps = config['base_pps']
    cfg.window_seconds = config['m2_window_sec']
    cfg.stage1_dwell_seconds = config['stage2_after_sec']
    cfg.stage2_block_seconds = config['block_duration_sec']
    cfg.meter_hard_timeout = config['m2_meter_lifetime_sec']
    cfg.detector_reset_seconds = config['m2_reset_sec']
    cfg.dense_threshold_pps = config['dense_pps']
    cfg.sparse_threshold_pps = config['sparse_pps']
    cfg.handover_threshold_floor_pps = config['handover_floor_pps']
    return cfg
