"""Opt-in, bounded M4 observability from immutable runtime snapshots."""
from dataclasses import asdict, dataclass, replace
from hashlib import blake2s
import json

from backend.api.m2_traffic import DASHBOARD_SESSION
from backend.security.m4.assessment import Method
from backend.security.m4.collection import CollectionSettings
from backend.security.m4.ingress import ApplicationSettings
from backend.security.m4.sessions import LiveVerificationSettings, WINDOW_SECONDS

SCHEMA = "marsnet.m4.dashboard.v1"
CLAIM_LIMIT = 8
RECENT_LIMIT = 12
EVIDENCE_LIMIT = 12
GROUP_LIMIT = 8
DEFAULTS = LiveVerificationSettings()


def parse_settings(values, current, stage3):
    keys = ("application", "collection", "live")
    if (type(values) is not dict or values.keys() != {*keys, "method"}
            or any(type(values[key]) is not bool for key in keys)):
        raise ValueError("Expected application, collection and live flags and a mathematical method")
    method = Method(values["method"])
    if values["collection"] and not values["application"]:
        raise ValueError("Evidence collection requires structured messages")
    if values["live"] and (not values["collection"] or not all(stage3)):
        raise ValueError("Live M4 requires evidence collection and the Stage 3 observer and scheduler")
    app, collect, live = current
    return (app or ApplicationSettings() if values["application"] else None,
            collect or CollectionSettings() if values["collection"] else None,
            replace(live or DEFAULTS, method=method) if values["live"] else None)


def settings_flags(settings):
    app, collection, live = settings
    return dict(application=app is not None, collection=collection is not None,
                live=live is not None, method=(live or DEFAULTS).method.value)


def settings_view(engine):
    active = settings_flags(engine.m4_settings())
    active["live"] = engine.live_verification is not None
    stage3 = engine.verification_settings()
    pending = engine.next_verification_settings or stage3
    return dict(active=active, next_run=settings_flags(engine.next_m4_settings or engine.m4_settings()),
                dependencies=dict(observer=stage3[0] is not None, scheduler=stage3[1] is not None,
                                  next_observer=pending[0] is not None, next_scheduler=pending[1] is not None,
                                  traffic_evidence=engine.traffic_evidence is not None),
                methods=tuple(method.value for method in Method))


def _claim_id(key):
    return f"{key.episode}:{key.claim_id}"


@dataclass(frozen=True, slots=True)
class Capture:
    meta: dict
    snapshot: object
    claims: tuple
    pending: tuple[str, ...]
    assessment: object


def capture_dashboard(engine, source, target=None):
    """Capture references only under the engine lock. No evidence is evaluated."""
    now = engine.t
    episode = engine.application_episode(source)
    snap = engine.live_verification_snapshot()
    if snap is not None:
        sessions = tuple(s for s in snap.sessions if s.deadline > now and engine.application_claim(s.claim_key) is not None)
        if sessions != snap.sessions:
            snap = replace(snap, sessions=sessions)
    claims = engine.application_ingress.registry.inspect(source, now) if engine.application_ingress else ()
    claims = tuple(sorted(claims, key=lambda item: (item.lifecycle != "current", -item.claim.provenance.received_at,
                                                   item.claim.key.claim_id)))
    selected = next((item for item in claims if _claim_id(item.claim.key) == target), None)
    if selected is not None and selected not in claims[:CLAIM_LIMIT]:
        claims = (selected, *claims[:CLAIM_LIMIT-1])
    claims = claims[:CLAIM_LIMIT]
    target = target or (_claim_id(claims[0].claim.key) if claims else None)
    pending = ()
    vehicle = engine.vehicles.get(source)
    if episode is not None and engine.verification_scheduler is not None and vehicle is not None:
        profile = engine.trust_catalog.lookup(vehicle.x, vehicle.y)[0]
        pending = engine.verification_scheduler.pending_claim_ids(
            source, episode, now, vehicle.rsu, None if profile.zone == "fallback" else profile.zone)
    assessment = None
    if snap is not None and target is not None:
        session = next((s for s in snap.sessions if s.claim_key.source_id == source
                        and _claim_id(s.claim_key) == target), None)
        if session is not None:
            assessment = engine.live_verification.session_assessment(session.session_id)
        else:
            assessment = next((o.assessment for o in reversed(snap.recent_outcomes)
                               if o.session.claim_key.source_id == source and _claim_id(o.session.claim_key) == target), None)
    limits = snap.settings if snap else engine.live_verification_settings or DEFAULTS
    return Capture(dict(schema=SCHEMA, session=DASHBOARD_SESSION, generation=engine.traffic_generation, time=now,
                        running=engine.running, vehicle=source, episode=episode, target=target,
                        settings=settings_view(engine),
                        limits=dict(sessions=limits.sessions, queries=limits.queries_per_window,
                                    offered_bytes=limits.offer_bytes_per_window,
                                    accepted_bytes=limits.accepted_reply_bytes_per_window, window=WINDOW_SECONDS)),
                   snap, claims, pending, assessment)


def _session(s, disposition=None):
    return dict(id=s.session_id, source=s.claim_key.source_id, episode=s.claim_key.episode,
                claim_id=s.claim_key.claim_id, target=_claim_id(s.claim_key), route=s.route.value,
                priority=s.lane.value, state=s.state.value, start=s.created_at, deadline=s.deadline,
                passive=len(s.passive_roots), active=len(s.active_roots), query_count=len(s.queries),
                queries=[asdict(q) for q in s.queries], outstanding=len(s.outstanding),
                method=s.method.value, assessed_at=s.last_assessed_at, disposition=disposition,
                reasons=s.reasons[:12])


def _root(key):
    return f"{key.source_id}/{key.episode}/{key.capture_id}"


def _assessment_detail(assessment):
    if assessment is None:
        return None
    weights = ({vote.root: vote.weight for vote in assessment.result.votes} if assessment.result else {})
    group_index = {root: (number, group) for number, group in enumerate(assessment.groups, 1) for root in group.roots}
    records = []
    for use in assessment.evidence[:EVIDENCE_LIMIT]:
        if use.observation is None:
            records.append(dict(reason=use.reason))
            continue
        obs = use.observation
        cap = obs.capture
        group_number, group = group_index.get(cap.key, (None, None))
        records.append(dict(source=cap.key.source_id, episode=cap.key.episode, observation=cap.observation_id,
                            root=_root(cap.key), reading=cap.reading.value, origin=asdict(obs.origin),
                            relays=[asdict(r) for r in obs.relays], capture=cap.captured_at, expiry=cap.expires_at,
                            scope=asdict(cap.coverage.scope), interval=(cap.coverage.covered_from, cap.coverage.covered_to),
                            full_coverage=use.full_coverage, quality=cap.quality, freshness=use.freshness,
                            direction=use.direction, weight=weights.get(cap.key), group=group_number,
                            group_reasons=group.grouping_reasons if group else (), reason=use.reason))
    return dict(method=assessment.method.value, time=assessment.evaluated_at,
                disposition=assessment.disposition.value, reasons=assessment.reasons[:12],
                direction=assessment.result.direction if assessment.result else None,
                unavailable=assessment.result.unavailable_reasons if assessment.result else (),
                diagnostics=asdict(assessment.diagnostics) if assessment.diagnostics else None,
                counts=asdict(assessment.counts), gates=[asdict(gate) for gate in assessment.gates], evidence=records,
                groups=[dict(id=n, representative=_root(g.representative), roots=len(g.roots), weight=g.weight,
                             direction=g.direction, disputed=g.disputed, reasons=g.grouping_reasons)
                        for n, g in enumerate(assessment.groups[:GROUP_LIMIT], 1)])


def dashboard_view(capture, known=None):
    meta, snap = capture.meta, capture.snapshot
    live = tuple(s for s in snap.sessions if s.deadline > meta["time"]) if snap else ()
    outcomes = snap.recent_outcomes if snap else ()
    live_by_key = {s.claim_key: s for s in live}
    done_by_key = {o.session.claim_key: o for o in outcomes}
    detail_session = next((s.session_id for s in live if s.claim_key.source_id == meta["vehicle"]
                           and _claim_id(s.claim_key) == meta["target"]), None)
    sessions = [_session(s, capture.assessment.disposition.value if capture.assessment and s.session_id == detail_session
                         else s.assessment_disposition) for s in live]
    history = [dict(_session(o.session, o.disposition), completed=o.completed_at, reasons=o.reasons[:12])
               for o in reversed(outcomes[-RECENT_LIMIT:])]
    handoffs = ([asdict(h) for h in reversed(snap.recent_handoffs) if h.disposition != "STARTED"][:RECENT_LIMIT]
                if snap else [])
    claims = []
    for item in capture.claims:
        claim, content = item.claim, item.claim.content
        session, outcome = live_by_key.get(claim.key), done_by_key.get(claim.key)
        state = (session.state.value if session else outcome.disposition if outcome else
                 "QUEUED" if item.lifecycle == "current" and claim.key.episode == meta["episode"]
                 and claim.key.claim_id in capture.pending else "UNEXAMINED")
        claims.append(dict(id=claim.key.claim_id, target=_claim_id(claim.key), source=claim.key.source_id,
                           episode=claim.key.episode, semantic_class=item.semantic_class.value, event=content.event_type,
                           scope=asdict(content.scope), observed=content.observed_at, valid_from=content.valid_from,
                           expires=content.expires_at, urgency=content.requested_urgency, blocked=content.values.blocked,
                           subject=content.values.subject_id, criticality=asdict(claim.criticality) if claim.criticality else None,
                           supersedes=content.supersedes, lifecycle=item.lifecycle, state=state,
                           session=session.session_id if session else outcome.session.session_id if outcome else None,
                           origin=asdict(claim.provenance), relays=[asdict(r) for r in item.relays]))
    body = dict(sessions=sessions, outcomes=history, handoffs=handoffs, claims=claims,
                assessment=_assessment_detail(capture.assessment))
    token = blake2s(json.dumps((meta["session"], meta["generation"], meta["vehicle"], meta["target"], body),
                               separators=(",", ":")).encode(), digest_size=12).hexdigest()
    usage = dict(sessions=len(live), outstanding=sum(len(s.outstanding) for s in live),
                 queries=snap.query_offers_in_window if snap else 0,
                 offered_bytes=snap.offered_bytes_in_window if snap else 0,
                 accepted_bytes=snap.accepted_reply_bytes_in_window if snap else 0)
    return dict(meta, token=token, usage=usage, counters=dict(snap.counters) if snap else {},
                **({"body": body} if token != known else {}))
