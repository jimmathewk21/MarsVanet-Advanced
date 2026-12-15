from dataclasses import replace
from threading import Event, Thread
from time import perf_counter_ns, sleep
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.core.handover import HandoverController
from backend.core.rsu_recovery import RSURecovery, State
from backend.security.intelligence_transport import AuthenticationError, ProtocolError
from tests.unit.test_handover import place
from tests.unit.test_m4_live_verification import make_live
from tests.unit.test_m4_messages import message, wire


def due(session):
    delay = session.retry_at_ns - perf_counter_ns()
    if delay > 0:
        sleep(delay / 1e9)
    return session.service()


def exchange(session, publication):
    now = perf_counter_ns()
    return session._link.submit(publication, logical_now=session._engine.t, ready_ns=now, prepared_ns=now).result(3.)


class RSURecoveryTests(unittest.TestCase):
    def setUp(self):
        self.sim = SimEngine(seed=14, mobility_model="lane_v2")
        self.vehicle = self.sim.vehicles["V01"]
        place(self.sim, self.vehicle, "RSU-1")
        self.owner = HandoverController(self.sim).ownership(self.vehicle.id)

    def session(self, owners=None, **kwargs):
        session = RSURecovery(self.sim, owners or (self.owner,), retry_seconds=.05, **kwargs)
        self.addCleanup(session.close)
        return session

    def change(self, score):
        self.sim.t += .1
        self.vehicle.reputation = score

    def test_warm_gap_conflict_reordered_and_duplicate_recovery(self):
        session = self.session()
        self.assertEqual(session.service(), State.HEALTHY)
        original = session.last_receipt
        first = session._publisher.snapshot(session._reader)
        self.assertEqual(exchange(session, first)["status"], "DUPLICATE")
        self.change(.8)
        dropped = session._publisher.refresh(session._keys[self.vehicle.id])
        self.change(.7)
        self.assertEqual(session.publish(self.vehicle.id), State.DEGRADED)
        self.assertEqual(session.reason, "GAP")
        self.assertFalse(session.ready)
        self.assertEqual(exchange(session, dropped)["status"], "STALE")
        self.assertEqual(due(session), State.RESTORED)
        self.assertTrue(session.ready)
        self.assertEqual(session.last_receipt.path, "warm")
        self.assertGreater(session.last_receipt.ready_ns, original.ready_ns)
        snapshot = session._publisher.snapshot(session._reader)
        key, record = snapshot.records[0]
        conflicting = replace(snapshot, snapshot=False,
                              records=((key, replace(record, values=("legacy", .5, None, "NORMAL", None, None))),))
        with patch.object(session._publisher, "refresh", return_value=conflicting):
            self.assertEqual(session.publish(self.vehicle.id), State.DEGRADED)
        self.assertEqual(session.reason, "CONFLICT")
        self.assertEqual(due(session), State.RESTORED)
        self.assertTrue(session.ready)
        self.change(.6)
        self.assertEqual(session.publish(self.vehicle.id), State.HEALTHY)

    def test_multiple_rsu_disconnect_and_worker_crash_rekey(self):
        other = self.sim.vehicles["V02"]
        place(self.sim, other, "RSU-2")
        self.vehicle.blocked_until = 1.
        bucket = {"tokens": 250., "rate": 500, "at": 0.}
        self.vehicle.meter_buckets[("m2", "m2")] = bucket
        second_owner = HandoverController(self.sim).ownership(other.id)
        first, second = self.session(), self.session((second_owner,))
        self.assertEqual(first.service(), State.HEALTHY)
        self.assertEqual(second.service(), State.HEALTHY)
        old = first._publisher.snapshot(first._reader)
        first_worker = first._link._process
        first_worker.terminate()  # only the child created by this test
        first_worker.join(2.)
        self.assertTrue(second.ready)
        second._link.close(abort=True)
        for session in (first, second):
            self.assertFalse(session.ready)
            self.assertEqual(session.service(), State.DISCONNECTED)
        self.sim.t = 1.  # original mitigation expiry during an actual worker outage
        for session in (first, second):
            self.assertEqual(due(session), State.RESTORED)
            self.assertTrue(session.ready)
            self.assertEqual(session.reaped_workers, 1)
        self.assertEqual(first.last_receipt.policy[0][1][1][1], "ALLOW")
        self.assertEqual(self.vehicle.blocked_until, 1.)
        self.assertIs(self.vehicle.meter_buckets[("m2", "m2")], bucket)
        self.assertNotEqual(first._publisher.grant.stream_id, old.stream_id)
        self.assertEqual(exchange(first, old)["status"], "INVALID")
        self.assertTrue(first.ready)

    def test_queue_exhaustion_and_slow_consumer_timeout(self):
        session = self.session()
        self.assertEqual(session.service(), State.HEALTHY)
        link = session._link
        release, entered = Event(), Event()
        receive = link._channel.receive

        def slow_receive():
            entered.set()
            if not release.wait(3):
                raise TimeoutError()
            return receive()

        def offer():
            now = perf_counter_ns()
            return link.submit(snapshot, logical_now=snapshot.issued_at, ready_ns=now, prepared_ns=now)

        snapshot = session._publisher.snapshot(session._reader)
        with patch.object(link._channel, "receive", side_effect=slow_receive):
            first = offer()
            try:
                self.assertTrue(entered.wait(2))
                pending = [offer() for _ in range(link._queue.maxsize)]
                self.assertTrue(all(future is not None for future in pending))
                self.assertIsNone(offer())
                self.assertEqual(session.service(), State.DISCONNECTED)
                self.assertEqual(session.reason, "QUEUE_FULL")
            finally:
                release.set()
            for future in [first, *pending]:
                with self.assertRaises(ProtocolError):
                    future.result(timeout=3)
        self.assertEqual(due(session), State.RESTORED)
        self.assertEqual(session.peak_queue, link._queue.maxsize)
        session._io_timeout = .2  # constrain the test's receipt wait after bootstrap
        link = session._link
        entered.clear()
        release.clear()
        receive = link._channel.receive
        self.change(.5)
        result = []
        with patch.object(link._channel, "receive", side_effect=slow_receive):
            task = Thread(target=lambda: result.append(session.publish(self.vehicle.id)))
            task.start()
            try:
                self.assertTrue(entered.wait(2))
                before = self.sim.t
                self.sim.step(.1)
                self.assertGreater(self.sim.t, before)
                task.join(2.)
                self.assertEqual(result, [State.DISCONNECTED])
                self.assertEqual(session.reason, "TRANSPORT_TIMEOUT")
                self.assertEqual(session.timeouts, 1)
            finally:
                release.set()
                task.join(3.)
        session._io_timeout = 1.5
        self.assertEqual(due(session), State.RESTORED)

    def test_publication_failure_and_expiry_restore_original_policy(self):
        self.vehicle.blocked_until = .5
        session = self.session()
        self.assertEqual(session.service(), State.HEALTHY)
        before = session.last_receipt.policy[0][1]
        self.assertEqual(before[1][1], "DROP")
        self.assertEqual(before[2][1], "ALLOW")
        with patch.object(session._publisher, "refresh", side_effect=ValueError("fixture")):
            self.assertEqual(session.publish(self.vehicle.id), State.DEGRADED)
        self.assertEqual(session.reason, "PUBLICATION_FAILED")
        self.sim.t = .5
        self.assertFalse(session.ready)
        self.assertEqual(due(session), State.RESTORED)
        self.assertEqual(self.vehicle.blocked_until, .5)
        self.assertEqual(session.last_receipt.policy[0][1][1][1], "ALLOW")

    def test_authentication_failure_is_terminal_and_scope_is_fenced(self):
        session = self.session()
        self.assertEqual(session.service(), State.HEALTHY)
        link = session._link
        self.change(.5)
        with patch.object(link._channel, "receive", side_effect=AuthenticationError("fixture")):
            self.assertEqual(session.publish(self.vehicle.id), State.REJECTED)
        self.assertEqual(session.reason, "AUTHENTICATION_FAILED")
        self.assertFalse(session.ready)
        self.assertTrue(link.reaped)
        self.assertEqual(session.service(), State.REJECTED)
        self.assertEqual(session.attempts, 1)

    def test_handover_interrupts_batch_and_rejects_late_confirmed_snapshot(self):
        other = self.sim.vehicles["V02"]
        place(self.sim, other, "RSU-1")
        authority = HandoverController(self.sim)
        session = self.session((self.owner, authority.ownership(other.id)))
        submit = session._exchange

        def move_before_ack(publication, started):
            response = submit(publication, started)
            self.assertEqual((response["status"], response["present"]), ("APPLIED", 2))
            place(self.sim, self.vehicle, "RSU-2")
            return response

        with patch.object(session, "_exchange", side_effect=move_before_ack):
            self.assertEqual(session.service(), State.REJECTED)
        self.assertEqual(session.reason, "STALE_OWNERSHIP")
        self.assertIsNone(session.last_receipt)
        self.assertFalse(authority.is_current(self.owner))
        self.assertEqual(self.session().service(), State.REJECTED)
        current = authority.ownership(self.vehicle.id)
        recovered = self.session((current,))
        self.assertEqual(recovered.service(), State.HEALTHY)
        self.assertTrue(recovered.ready)

    def test_controller_restart_rejects_same_numbered_epoch_and_reset(self):
        old = self.session()
        self.assertEqual(old.service(), State.HEALTHY)
        cached = old._publisher.snapshot(old._reader)
        old.close()
        restarted = SimEngine(seed=14, mobility_model="lane_v2")
        place(restarted, restarted.vehicles["V01"], "RSU-1")
        authority = HandoverController(restarted)
        current = authority.ownership(self.vehicle.id)
        self.assertEqual((current.generation, current.epoch), (self.owner.generation, self.owner.epoch))
        self.assertFalse(authority.is_current(self.owner))
        with RSURecovery(restarted, (self.owner,)) as stale:
            self.assertEqual(stale.service(), State.REJECTED)
            self.assertEqual(stale.attempts, 0)
        with RSURecovery(restarted, (current,)) as session:
            self.assertEqual(session.service(), State.HEALTHY)
            self.assertEqual(exchange(session, cached)["status"], "INVALID")
            restarted.reset()
            self.assertEqual(session.service(), State.REJECTED)
            self.assertEqual(session.reason, "STALE_OWNERSHIP")

    def test_repeated_failures_have_cooldown_and_terminal_budget(self):
        session = self.session(max_attempts=2)
        with patch("backend.core.rsu_recovery.LoopbackPublisher", side_effect=OSError("fixture")) as connect:
            self.assertEqual(session.service(), State.DISCONNECTED)
            self.assertEqual(session.service(), State.DISCONNECTED)
            self.assertEqual(connect.call_count, 1)
            self.assertEqual(due(session), State.EXHAUSTED)
            self.assertEqual(session.service(), State.EXHAUSTED)
            self.assertEqual(connect.call_count, 2)
        self.assertFalse(session.ready)
        self.assertIsNone(session._publisher)

    def test_recovery_never_replays_application_evidence_or_reputation_updates(self):
        sim = make_live()
        sim.set_config({"trust_mode": "adaptive"})
        sim._associate()
        vehicle = sim.vehicles["V01"]
        owner = HandoverController(sim).ownership(vehicle.id)
        payload = wire(message(sim))
        original = sim.send_application_message(vehicle.id, owner.rsu, payload).claim
        trust = vehicle.adaptive_trust
        with RSURecovery(sim, (owner,), retry_seconds=.05) as session:
            self.assertEqual(session.service(), State.HEALTHY)
            session._link.close(abort=True)
            self.assertEqual(session.service(), State.DISCONNECTED)
            self.assertEqual(due(session), State.RESTORED)
            replay = sim.send_application_message(vehicle.id, owner.rsu, payload)
            self.assertEqual(replay.status, "duplicate")
            self.assertIs(sim.application_claim(original.key), original)
            self.assertIs(vehicle.adaptive_trust, trust)
            self.assertEqual(len(sim.application_claims_for_source(vehicle.id, original.key.episode)), 1)
