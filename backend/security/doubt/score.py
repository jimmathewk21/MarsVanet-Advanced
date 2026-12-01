"""Pure eligibility and aggregation of the two behavioral evidence families."""
from math import isfinite

from backend.security.m2_traffic.preprocessing import TIME_EPSILON, VOLUME_FEATURES

from .models import FamilyScore


VOLUME_NAMES = tuple(feature.name for feature in VOLUME_FEATURES)


def traffic_score(evidence, read_status, reference_age, reference_max_age, settings):
    if evidence is None:
        return FamilyScore(None, (read_status.upper(),))
    quality, baseline = evidence.quality, evidence.baseline
    reasons = evidence.reason_codes
    if read_status != "available":
        return FamilyScore(None, (read_status.upper(), *reasons))
    if (not quality.complete or quality.truncated or not quality.valid
            or quality.coverage + TIME_EPSILON < settings.m2_min_coverage):
        return FamilyScore(None, ("INELIGIBLE_TRAFFIC_COVERAGE", *reasons))
    if not quality.context_stable:
        return FamilyScore(None, tuple(dict.fromkeys(("CONTEXT_TRANSITION", *reasons))))
    if not quality.baseline_available or baseline.selection != "matched":
        return FamilyScore(None, reasons or ("INSUFFICIENT_BASELINE",))
    if (reference_age is None or reference_max_age is None
            or not 0 <= reference_age <= reference_max_age + TIME_EPSILON):
        return FamilyScore(None, ("STALE_REFERENCE", *reasons))
    if baseline.scope not in settings.m2_reference_scopes:
        return FamilyScore(None, ("REFERENCE_SCOPE_EXCLUDED", *reasons))
    volume = {field.name: field for field in evidence.features if field.name in VOLUME_NAMES}
    if any(name not in volume or volume[name].missing or volume[name].invalid
           or not volume[name].baseline_sample_sufficient or volume[name].deviation is None
           or not isfinite(volume[name].deviation) or not -1 <= volume[name].deviation <= 1
           for name in VOLUME_NAMES):
        return FamilyScore(None, ("INSUFFICIENT_VOLUME_SUPPORT", *reasons))
    score = max(0.0, *(volume[name].deviation for name in VOLUME_NAMES))
    return FamilyScore(score, (("OUTGOING_VOLUME_ELEVATED" if score else "OUTGOING_VOLUME_SUPPORTED"), *reasons))


def physical_score(fresh, had_observations, diagnostic, settings, enabled):
    if not enabled:
        return FamilyScore(None, ("M3_DISABLED",))
    codes = (diagnostic.kind,) if diagnostic is not None else ()
    strongest = max((item.severity for item in fresh if item.severity is not None), default=0)
    if strongest > 0:
        return FamilyScore(strongest, ("PHYSICAL_INCONSISTENCY", *codes))
    if sum(item.kind == "COMPARABLE_PASS" for item in fresh) >= settings.min_comparable_checks:
        return FamilyScore(0.0, ("COMPARABLE_PHYSICAL_CHECKS", *codes))
    reason = ("INSUFFICIENT_COMPARABLE_CHECKS" if fresh else
              "STALE_PHYSICAL_OBSERVATIONS" if had_observations else "NO_PHYSICAL_OBSERVATIONS")
    return FamilyScore(None, (reason, *codes))


def aggregate(m2: FamilyScore, m3: FamilyScore):
    """Maximum, supported mean, complete-input sensitivity interval, and evidence gap."""
    supported = tuple(family.score for family in (m2, m3) if family.usable)
    total = sum(supported)
    missing = 2 - len(supported)
    return (max(supported, default=None), total / len(supported) if supported else None,
            (total / 2, (total + missing) / 2), missing / 2)
