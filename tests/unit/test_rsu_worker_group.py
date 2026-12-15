from dataclasses import asdict, replace
import json
from time import perf_counter_ns
import unittest

from backend.core.engine import SimEngine
from backend.core.handover import HandoverController
from backend.core.rsu_intelligence import open_rsu_publisher
from backend.core.rsu_recovery import RSURecovery, State
from backend.security.intelligence import CLASSIFICATION, FIELDS, IntelligenceKey, encode_publication
from backend.security.intelligence_transport import LoopbackPublisher
from backend.security.rsu_worker_group import RSUWorkerGroup
from tests.unit.test_handover import place
from tests.unit.test_rsu_recovery import due


def send(link, message, logical=None):
    now = perf_counter_ns()
    logical = message.issued_at if logical is None else logical
    return link.submit(message, logical_now=logical, ready_ns=now, prepared_ns=now).result(timeout=3.)


class WorkerGroupTests(unittest.TestCase):
    def setUp(self):
        self.sim = SimEngine(seed=14)
        for number in (1, 2, 3):
            place(self.sim, self.sim.vehicles[f"V{number:02}"], f"RSU-{number}")

    def stream(self, number):
        reader, key = object(), IntelligenceKey(f"V{number:02}", "serving")
        publisher = open_rsu_publisher(self.sim, f"RSU-{number}", reader, (key,), expires_at=5.)
        publisher.refresh(key)
        return publisher, publisher.snapshot(reader)

    def test_scope_capacity_and_channel_failure_are_independent(self):
        first, a = self.stream(1)
        second, b = self.stream(2)
        third, _ = self.stream(3)
        with RSUWorkerGroup(capacity=2) as group:
            with LoopbackPublisher(first.grant, group=group) as one, LoopbackPublisher(second.grant, group=group) as two:
                self.assertEqual(group.metrics()["active"], 2)
                with self.assertRaisesRegex(OSError, "capacity"):
                    LoopbackPublisher(third.grant, group=group)
                self.assertEqual(send(one, b)["status"], "INVALID")
                wrong_subject = replace(a, records=b.records)
                self.assertEqual(send(one, wrong_subject)["status"], "UNAUTHORIZED")
                self.assertEqual(send(one, a)["status"], "APPLIED")
                one.close(abort=True)
                self.assertTrue(one.reaped)
                self.assertEqual(send(two, b)["status"], "APPLIED")
                self.assertEqual(send(two, b)["status"], "DUPLICATE")
                self.assertFalse(group.exited)
        self.assertEqual(group.exitcode, 0)

    def test_rebind_uses_new_authority_and_group_exit_fences_all_channels(self):
        authority = HandoverController(self.sim)
        with RSUWorkerGroup() as group:
            with RSURecovery(self.sim, (authority.ownership("V01"),), worker_group=group, retry_seconds=.05) as a, \
                    RSURecovery(self.sim, (authority.ownership("V02"),), worker_group=group, retry_seconds=.05) as b:
                self.assertEqual(a.service(), State.HEALTHY)
                self.assertEqual(b.service(), State.HEALTHY)
                previous = a._publisher.snapshot(a._reader)
                a._link.close(abort=True)
                self.assertEqual(a.service(), State.DISCONNECTED)
                self.assertEqual(due(a), State.RESTORED, a.reason)
                self.assertEqual(a.last_receipt.path, "rebind")
                self.assertEqual((a.retired_sessions, a.reaped_workers), (1, 0))
                self.assertEqual(send(a._link, previous)["status"], "INVALID")
                self.assertTrue(b.ready)
                group._process.terminate()  # This test owns this child only.
                group._process.join(2.)
                for session in (a, b):
                    self.assertFalse(session.ready)
                    self.assertEqual(session.service(), State.DISCONNECTED)
                self.assertTrue(group.exited)
        self.assertIsNotNone(group.exitcode)

    def test_encoder_preserves_previous_wire_bytes(self):
        first, snapshot = self.stream(1)
        key = snapshot.records[0][0]
        self.sim.t = .25
        self.sim.vehicles[key.subject].reputation = .6
        update = first.refresh(key)
        withdrawal = replace(update, records=((key, None),))
        for message in (snapshot, update, withdrawal):
            data = asdict(message)
            for index, (row_key, record) in enumerate(message.records):
                if record is not None:
                    data["records"][index][1]["values"] = dict(zip(FIELDS[row_key.kind], record.values))
            if not message.snapshot:
                data["classification"] = CLASSIFICATION[key.kind]
            self.assertEqual(encode_publication(message), json.dumps(data, separators=(",", ":"),
                                                                     allow_nan=False).encode("ascii"))
