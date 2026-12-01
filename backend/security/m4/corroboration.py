"""Pure experimental assessment of Stage 4C evidence. No runtime integration."""
from collections import Counter
from dataclasses import replace
from math import fsum

from .assessment import (ASSESSMENT_SCHEMA, MAX_OBSERVATIONS, Assessment, BehavioralTrust,
                         CorroborationSettings, Disposition, EvidenceCounts, EvidenceUse, GateResult,
                         GroupDiagnostics, LineageKind, Method, MethodResult, MethodVote)
from .claims import (CLAIM_SCHEMA, COLLISION, MAX_VALIDITY, Claim, ClaimContent, ClaimKey, LaneScope,
                     Obstruction, Provenance, identifier, integer, number)
from .independence import group_evidence, normalize_lineage, root_order
from .observation_store import EvidenceMatches
from .observations import (MAX_CAPTURE_AGE, OBSERVATION_SCHEMA, Capture, CaptureKey, Coverage, EvidenceScope,
                           Observation, Reading, applicability, contains)

METHOD_VERSION = "v1"


def _valid_scope(scope):
    if (type(scope) is not LaneScope or scope.coordinate_frame != "marsnet_map_m"
            or type(scope.bounds) is not tuple or len(scope.bounds) != 4):
        raise ValueError("Invalid observation scope")
    x0, y0, x1, y1 = (number(value, -1e5, 1e5) for value in scope.bounds)
    if not (x0 < x1 and y0 < y1):
        raise ValueError("Invalid observation extent")
    identifier(scope.road_id)
    identifier(scope.lane_id)


def _valid_receipt(receipt, start, now):
    if type(receipt) is not Provenance:
        raise ValueError("Missing delivery receipt")
    identifier(receipt.sender_id)
    identifier(receipt.ingress_rsu)
    integer(receipt.sender_episode, 1)
    number(receipt.received_at, start, now)


def _validate_observation(observation, now):
    """Defend the math boundary even when an in-process caller constructed a record."""
    if type(observation) is not Observation or type(observation.capture) is not Capture:
        raise ValueError("Expected a delivered observation")
    capture = observation.capture
    key = capture.key
    coverage = capture.coverage
    if (type(key) is not CaptureKey or type(coverage) is not Coverage or type(coverage.capable) is not bool
            or capture.schema != OBSERVATION_SCHEMA or type(capture.reading) is not Reading
            or type(observation.relays) is not tuple or len(observation.relays) > 4):
        raise ValueError("Invalid capture contract")
    integer(key.run_id)
    integer(key.episode, 1)
    for field in (key.source_id, key.capture_id, capture.observation_id, capture.sensor_id, capture.predicate):
        identifier(field)
    number(capture.quality, 0, 1)
    number(capture.uncertainty_m, 0, 100)
    start = number(coverage.covered_from, 0, 1e9)
    end = number(coverage.covered_to, start, 1e9)
    captured = number(capture.captured_at, end, min(1e9, start + MAX_CAPTURE_AGE))
    available = number(capture.available_at, captured, 1e9)
    expiry = number(capture.expires_at, available, min(1e9, captured + MAX_CAPTURE_AGE))
    if expiry <= available:
        raise ValueError("Invalid capture validity")
    _valid_scope(coverage.scope)
    if type(coverage.position) is not tuple or len(coverage.position) != 3:
        raise ValueError("Invalid capture pose")
    x, y, heading = coverage.position
    number(x, -1e5, 1e5)
    number(y, -1e5, 1e5)
    number(heading, 0, 360)
    if capture.reading is Reading.OBSTRUCTION:
        _valid_scope(capture.measured_scope)
        if not coverage.capable or not contains(coverage.scope, capture.measured_scope):
            raise ValueError("Missing affirmative coverage")
    elif (capture.measured_scope is not None or (capture.reading is Reading.CHECKED_CLEAR and not coverage.capable)
          or (capture.reading is Reading.HEARSAY and coverage.capable)):
        raise ValueError("Invalid reading")
    origin = observation.origin
    _valid_receipt(origin, available, now)
    if (origin.sender_id, origin.sender_episode) != (key.source_id, key.episode) or origin.received_at >= expiry:
        raise ValueError("Receipt origin mismatch")
    for relay in observation.relays:
        _valid_receipt(relay, origin.received_at, now)
        if relay.sender_id == key.source_id or relay.received_at >= expiry:
            raise ValueError("Invalid relay receipt")


def freshness(capture, now, horizon):
    """Linear age discount down to the earlier of expiry and horizon."""
    age = now - capture.captured_at
    window = min(horizon, capture.expires_at - capture.captured_at)
    return min(1.0, max(0.0, 1.0 - age / window))


def _classify(claim, scope, observation, bucket, now, horizon):
    try:
        _validate_observation(observation, now)
    except (TypeError, ValueError):
        return EvidenceUse(None, "INVALID_OBSERVATION")
    capture = observation.capture
    if capture.key.run_id != claim.key.run_id:
        return EvidenceUse(observation, "WRONG_RUN")
    if capture.key.source_id == claim.key.source_id:
        return EvidenceUse(observation, "CLAIMANT_ORIGIN")
    if now >= capture.expires_at:
        return EvidenceUse(observation, "OBSERVATION_EXPIRED")
    match = applicability(capture, scope)
    if match == "outside_scope":
        return EvidenceUse(observation, "OUTSIDE_SCOPE")
    if match == "unknown" or bucket == "unknown":
        reason = "HEARSAY" if capture.reading is Reading.HEARSAY else "UNKNOWN_READING"
        return EvidenceUse(observation, reason)
    if claim.content.values.subject_id is not None:
        return EvidenceUse(observation, "SUBJECT_ATTRIBUTION_UNAVAILABLE")
    if match == "ambiguous" or bucket == "ambiguous":
        return EvidenceUse(observation, "AMBIGUOUS_MATCH")
    coverage = capture.coverage
    full = (coverage.covered_from <= scope.start <= scope.end <= coverage.covered_to
            and contains(coverage.scope, scope.lane, capture.uncertainty_m))
    direction = 1 if (capture.reading is Reading.OBSTRUCTION) == claim.content.values.blocked else -1
    return EvidenceUse(observation, "ELIGIBLE", direction, freshness(capture, now, horizon), full)


def _receipt_order(receipt):
    return receipt.received_at, receipt.sender_id, receipt.sender_episode, receipt.ingress_rsu


def _copy_order(item):
    record = item.observation
    return (item.direction is not None, item.reason, _receipt_order(record.origin),
            -len(record.relays), tuple(_receipt_order(relay) for relay in record.relays))


def filter_evidence(claim, scope, matches, now, horizon):
    roots, invalid = {}, []
    for bucket in ("usable", "ambiguous", "unknown"):
        for observation in getattr(matches, bucket):
            item = _classify(claim, scope, observation, bucket, now, horizon)
            if item.observation is None:
                invalid.append(item)
            else:
                roots.setdefault(observation.capture.key, []).append(item)
    decisions = []
    for key in sorted(roots, key=root_order):
        copies = sorted(roots[key], key=_copy_order)
        reference = copies[0]
        if any(copy.observation.capture != reference.observation.capture for copy in copies[1:]):
            decisions.extend(EvidenceUse(copy.observation, "CONFLICTING_ROOT") for copy in copies)
            continue
        decisions.append(reference)
        decisions.extend(EvidenceUse(copy.observation, "DUPLICATE_ROOT") for copy in copies[1:])
    return (*decisions, *invalid)


def _aggregate(positive, negative):
    total = fsum((positive, negative))
    if not total:
        return None
    return (positive - negative) / total


def _leave_one_out(groups):
    if len(groups) < 2:
        return None
    # Left and right sign-specific sums avoid subtracting a dominant weight
    # from the total, which can erase the tiny weights that remain.
    suffix = [(0.0, 0.0)] * (len(groups) + 1)
    for i in range(len(groups) - 1, -1, -1):
        group = groups[i]
        p, n = suffix[i + 1]
        suffix[i] = (fsum((p, group.weight)), n) if group.direction > 0 else (p, fsum((n, group.weight)))
    p = n = 0.0
    values = []
    for index, group in enumerate(groups):
        sp, sn = suffix[index + 1]
        values.append(_aggregate(fsum((p, sp)), fsum((n, sn))))
        if group.direction > 0:
            p = fsum((p, group.weight))
        else:
            n = fsum((n, group.weight))
    return min(values), max(values)


def group_diagnostics(groups):
    usable = tuple(group for group in groups if group.weight > 0)
    positives = tuple(group.weight for group in usable if group.direction > 0)
    negatives = tuple(group.weight for group in usable if group.direction < 0)
    p, n = fsum(positives), fsum(negatives)
    strength = fsum((p, n))
    full = sum(group.full_coverage for group in usable)
    disputed = sum(group.disputed for group in groups)
    if not strength:
        return GroupDiagnostics(None, 0.0, 0.0, 0.0, None, None, None, None, 0, 0, disputed, 0, 0)
    largest = max(group.weight for group in usable)
    scaled = tuple(group.weight / largest for group in usable)
    neff = min(float(len(usable)), fsum(scaled)**2 / fsum(weight**2 for weight in scaled))
    return GroupDiagnostics(_aggregate(p, n), strength, p, n, 2 * min(p, n) / strength, neff,
                            _leave_one_out(usable), largest / strength, len(positives), len(negatives),
                            disputed, full, len(usable) - full)


def _trust_index(trust):
    table = {}
    for snapshot in trust:
        if type(snapshot) is not BehavioralTrust:
            raise ValueError("Invalid behavioral trust input")
        key = snapshot.run_id, snapshot.source_id, snapshot.episode
        if table.setdefault(key, snapshot) != snapshot:
            raise ValueError("Conflicting behavioral trust snapshots")
    return table


def score_method(method, evidence, groups, diagnostics, trust, now, max_trust_age):
    if method is Method.GROUPED:
        votes = tuple(MethodVote(group.representative, group.direction, group.weight,
                                 reason="DISPUTED_GROUP" if group.disputed else None) for group in groups)
        return MethodResult(diagnostics.direction, diagnostics.strength, votes)
    votes = []
    for item in evidence:
        capture = item.observation.capture
        key = capture.key
        if method is Method.UNWEIGHTED:
            votes.append(MethodVote(key, item.direction, 1.0))
            continue
        snapshot = trust.get((key.run_id, key.source_id, key.episode))
        reason = None
        if snapshot is None:
            reason = "TRUST_UNAVAILABLE"
        elif not 0 <= now - snapshot.sampled_at <= max_trust_age:
            reason = "TRUST_OUTSIDE_TIME_WINDOW"
        elif snapshot.confidence is None:
            reason = "ADAPTIVE_CONFIDENCE_UNAVAILABLE"
        weight = None if reason else snapshot.reputation * snapshot.confidence * capture.quality * item.freshness
        votes.append(MethodVote(key, item.direction, weight, snapshot, reason))
    missing = tuple(sorted({vote.reason for vote in votes if vote.reason is not None}))
    if missing:
        return MethodResult(None, None, tuple(votes), missing)
    p = fsum(vote.weight for vote in votes if vote.direction > 0)
    n = fsum(vote.weight for vote in votes if vote.direction < 0)
    return MethodResult(_aggregate(p, n), fsum((p, n)), tuple(votes))


def evaluate_gates(gates, result, diagnostics):
    d, score = diagnostics, result.direction
    common_direction = (score is not None and d.direction is not None and score * d.direction > 0)
    stable = (common_direction and d.leave_one_out is not None
              and (d.leave_one_out[0] >= gates.min_stability if score > 0
                   else d.leave_one_out[1] <= -gates.min_stability))
    checks = (
        (Disposition.CONFLICT, (
            ("NO_WITHIN_GROUP_CONFLICT", d.disputed_groups == 0),
            ("ACCEPTABLE_CONFLICT", d.conflict is None or d.conflict <= gates.max_conflict),
        )),
        (Disposition.INSUFFICIENT, (
            ("MIN_USABLE_STRENGTH", d.strength > 0 and d.strength >= gates.min_strength),
            ("MIN_DISTINCT_GROUPS", d.positive_groups + d.negative_groups >= gates.min_groups),
            ("MIN_EFFECTIVE_GROUPS", d.effective_groups is not None and d.effective_groups >= gates.min_effective_groups),
            ("MAX_GROUP_SHARE", d.largest_weight_share is not None and d.largest_weight_share <= gates.max_group_share),
            ("MIN_FULL_COVERAGE", d.full_coverage_groups >= gates.min_full_coverage_groups),
        )),
        (Disposition.UNSTABLE, (
            ("MIN_AGREED_DIRECTION", common_direction and min(abs(score), abs(d.direction)) >= gates.min_direction),
            ("DIRECTIONAL_STABILITY", stable),
        )),
    )
    return tuple(GateResult(name, passed, failure) for failure, entries in checks for name, passed in entries)


def _disposition(results, result):
    if result.unavailable_reasons:
        return Disposition.NON_ASSESSABLE
    if not results:
        return Disposition.DIAGNOSTIC_ONLY
    failure = next((gate.on_failure for gate in results if not gate.passed), None)
    if result.direction is None and failure is not Disposition.CONFLICT:
        return Disposition.INSUFFICIENT
    if failure is not None:
        return failure
    return Disposition.CORROBORATED if result.direction > 0 else Disposition.CONTRADICTED


def _validate_claim(claim):
    key, content = claim.key, claim.content
    if (type(content) is not ClaimContent or type(content.values) is not Obstruction
            or type(content.values.blocked) is not bool or key.claim_id != content.claim_id):
        raise ValueError("Invalid delivered claim")
    if content.values.subject_id is not None:
        identifier(content.values.subject_id)
    start = number(content.valid_from, 0, 1e9)
    number(content.observed_at, start, 1e9)
    number(content.expires_at, content.observed_at, min(1e9, start + MAX_VALIDITY))
    number(content.time_uncertainty, 0, 5)
    if content.observed_at >= content.expires_at:
        raise ValueError("Invalid claim validity")
    _valid_scope(content.scope)
    _valid_receipt(claim.provenance, content.observed_at - 1e-8, 1e9)
    origin = claim.provenance
    if (origin.sender_id, origin.sender_episode) != (key.source_id, key.episode) or origin.received_at >= content.expires_at:
        raise ValueError("Claim delivery origin mismatch")


def assess_claim(claim: Claim, matches: EvidenceMatches, now: float, *, method=Method.GROUPED,
                 settings=CorroborationSettings(), trust=(), lineage=()) -> Assessment:
    """Assess a bounded delivered snapshot. Callers own any later collection decision."""
    if (type(claim) is not Claim or type(claim.key) is not ClaimKey
            or type(method) is not Method or type(settings) is not CorroborationSettings):
        raise ValueError("Expected a typed claim, method and settings")
    now = number(now, 0, 1e9)
    integer(claim.key.run_id)
    integer(claim.key.episode, 1)
    identifier(claim.key.source_id)
    identifier(claim.key.claim_id)
    base = Assessment(ASSESSMENT_SCHEMA, claim.key, now, method, METHOD_VERSION, settings, None, (), (),
                      EvidenceCounts(0, 0, 0, 0, 0, 0, ()), None, None, (), Disposition.NON_ASSESSABLE, ())
    try:
        _validate_claim(claim)
    except (TypeError, ValueError):
        return replace(base, reasons=("INVALID_DELIVERED_CLAIM",))
    content = claim.content
    if content.schema != CLAIM_SCHEMA or content.predicate != COLLISION:
        return replace(base, reasons=("UNSUPPORTED_CLAIM",))
    if now >= content.expires_at:
        return replace(base, reasons=("CLAIM_EXPIRED",))
    if now < content.observed_at or now < claim.provenance.received_at:
        return replace(base, reasons=("CLAIM_NOT_CURRENT",))
    scope = EvidenceScope.from_claim(claim)
    if (type(matches) is not EvidenceMatches or type(trust) is not tuple or type(lineage) is not tuple
            or any(type(getattr(matches, bucket)) is not tuple for bucket in ("usable", "ambiguous", "unknown"))):
        return replace(base, scope=scope, reasons=("INVALID_EVIDENCE_INPUT",))
    raw = len(matches.usable) + len(matches.ambiguous) + len(matches.unknown)
    if raw > MAX_OBSERVATIONS or len(trust) > MAX_OBSERVATIONS or len(lineage) > 2 * MAX_OBSERVATIONS:
        return replace(base, scope=scope, counts=EvidenceCounts(raw, 0, 0, 0, 0, raw, (("INPUT_CAPACITY", raw),)),
                       reasons=("INPUT_CAPACITY",))
    try:
        normalized = normalize_lineage(lineage, claim.key.run_id)
        trust_by_source = _trust_index(trust)
    except ValueError:
        return replace(base, scope=scope, reasons=("INVALID_PROVENANCE_INPUT",))
    evidence = filter_evidence(claim, scope, matches, now, settings.freshness_horizon)
    capture_links = tuple(link for link in normalized if link.kind is LineageKind.CAPTURE_CHAIN)
    claimant_chains = {link.lineage_id for link in capture_links if link.root.source_id == claim.key.source_id}
    echoes = {link.root for link in capture_links if link.lineage_id in claimant_chains}
    if echoes:
        evidence = tuple(EvidenceUse(item.observation, "DEPENDENT_ON_CLAIMANT")
                         if item.direction is not None and item.observation.capture.key in echoes else item
                         for item in evidence)
    eligible = tuple(item for item in evidence if item.direction is not None)
    groups = group_evidence(eligible, normalized)
    diagnostics = group_diagnostics(groups)
    result = score_method(method, eligible, groups, diagnostics, trust_by_source, now, settings.trust_max_age)
    exclusions = Counter(item.reason for item in evidence if item.direction is None)
    roots = {item.observation.capture.key for item in evidence if item.observation is not None}
    counts = EvidenceCounts(raw, len(eligible), len(roots), len(groups),
                           exclusions["UNKNOWN_READING"] + exclusions["HEARSAY"], sum(exclusions.values()),
                           tuple(sorted(exclusions.items())))
    gated = evaluate_gates(settings.gates, result, diagnostics) if settings.gates else ()
    reasons = (*result.unavailable_reasons, *(gate.name for gate in gated if not gate.passed))
    if result.direction is None and not result.unavailable_reasons:
        reasons = (*reasons, "NO_USABLE_WEIGHT")
    return Assessment(ASSESSMENT_SCHEMA, claim.key, now, method, METHOD_VERSION, settings, scope, evidence, groups,
                      counts, result, diagnostics, gated, _disposition(gated, result), reasons)
