from dataclasses import replace
from functools import partial
import multiprocessing as mp
import os
from secrets import token_bytes
import socket
from threading import Event
from time import perf_counter_ns
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.core.rsu_intelligence import open_rsu_publisher
from backend.security.enforcement import ObservationRef
from backend.security.intelligence import (
    IntelligenceKey, IntelligencePublisher, Summary, decode_publication, encode_publication,
)
from backend.security.intelligence_transport import (
    Channel, HEADER, LoopbackPublisher, MAX_FRAME, ProtocolError, ReplicaClock,
)


class FrameTests(unittest.TestCase):
    def pair(self):
        left, right = socket.socketpair(socket.AF_INET)
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        return left, right

    def test_wrong_secret_rejected_before_decoding(self):
        sender, receiver = self.pair()
        Channel(sender, token_bytes(32), controller=True).send(b"not-json")
        with self.assertRaisesRegex(ProtocolError, "authentication"):
            Channel(receiver, token_bytes(32), controller=False).receive()

    def test_same_direction_does_not_authenticate(self):
        sender, receiver = self.pair()
        key = token_bytes(32)
        Channel(sender, key, controller=True).send(b"C")
        with self.assertRaisesRegex(ProtocolError, "authentication"):
            Channel(receiver, key, controller=True).receive()

    def test_oversized_and_replayed_frames_rejected_at_header(self):
        for header, pattern in ((HEADER.pack(MAX_FRAME + 1, 0), "size"),
                                (HEADER.pack(1, 0), "sequence")):
            with self.subTest(pattern=pattern):
                sender, receiver = self.pair()
                key = token_bytes(32)
                channel = Channel(receiver, key, controller=False)
                if pattern == "sequence":
                    Channel(sender, key, controller=True).send(b"x")
                    self.assertEqual(channel.receive()[0], b"x")
                sender.sendall(header)
                with self.assertRaisesRegex(ProtocolError, pattern):
                    channel.receive()

    def test_clock_projection_and_stale_sample(self):
        clock = ReplicaClock(4., perf_counter_ns())
        stamp = perf_counter_ns()
        self.assertFalse(clock.sample(5., stamp))
        self.assertGreaterEqual(clock(), 5.)
        with self.assertRaises(ProtocolError):
            clock.sample(5., stamp - 1_000_000_000)
        with self.assertRaises(ProtocolError):
            clock.sample(4., perf_counter_ns())
        with patch("backend.security.intelligence_transport.perf_counter_ns", return_value=stamp + 3_000_000_000):
            self.assertEqual(clock(), float("inf"))
            self.assertTrue(clock.sample(8., stamp + 3_000_000_000))


class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.reader = object()
        self.key = IntelligenceKey("V01", "serving")
        self.research = IntelligenceKey("V01", "candidate")
        self.source = IntelligencePublisher("controller", "RSU-1", 2, self.reader,
                                            (self.key, self.research), 30.,
                                            lambda: self.now, lambda key: True, self.capture)

    @staticmethod
    def capture(key, now):
        if key.kind == "candidate":
            evidence = ObservationRef("stage5-candidate", 2, 1, 0.)
            return Summary(evidence, 10., (.79, .3, "UPDATED"))
        evidence = ObservationRef("sim-policy", 2, int(now), now)
        return Summary(evidence, now + 3., ("legacy", .75, None, "NORMAL", None, None))

    def enqueue(self, link, message):
        now = perf_counter_ns()
        return link.submit(message, logical_now=self.now, ready_ns=now, prepared_ns=now)

    def send(self, link, message):
        return self.enqueue(link, message).result(timeout=6)

    def test_sender_keeps_foreign_scope_data_off_channel_and_releases_key(self):
        self.source.refresh(self.key)
        snapshot = self.source.snapshot(self.reader)
        with LoopbackPublisher(self.source.grant) as link:
            with patch.object(link._channel, 'send', wraps=link._channel.send) as send:
                revoked = replace(snapshot, stream_id="previous-stream")
                subject = replace(snapshot, records=((IntelligenceKey("V09", "serving"), snapshot.records[0][1]),))
                region = replace(snapshot, records=((IntelligenceKey("other-zone", "regional"), snapshot.records[0][1]),))
                for message, status in ((revoked, "INVALID"), (subject, "UNAUTHORIZED"), (region, "UNAUTHORIZED")):
                    receipt = self.send(link, message)
                    self.assertEqual((receipt["status"], receipt["frame_bytes"]), (status, 0))
                send.assert_not_called()
                self.assertEqual(self.send(link, snapshot)["status"], "APPLIED")
                send.assert_called_once()
        self.assertTrue(link.reaped)
        self.assertEqual(link._channel.key, b"")

    def test_schema_requires_exact_fields_and_round_trips(self):
        update = self.source.refresh(self.research)
        encoded = encode_publication(update)
        self.assertEqual(decode_publication(encoded), update)
        self.assertEqual(decode_publication(encode_publication(self.source.snapshot(self.reader))),
                         self.source.snapshot(self.reader))
        for data in (b"not-json", b"[]", encoded.replace(b'"research"', b'"serving"'),
                     b'{"schema":"first","schema":"second"}'):
            with self.assertRaises(ValueError):
                decode_publication(data)

    def test_separate_process_scope_order_recovery_timing_and_cleanup(self):
        received, child_output = mp.get_context("spawn").Pipe(duplex=False)
        self.addCleanup(received.close)
        self.addCleanup(child_output.close)
        with LoopbackPublisher(self.source.grant, consume=partial(_report_record, child_output)) as link:
            child_output.close()
            initial = self.send(link, self.source.snapshot(self.reader))
            self.assertEqual(initial["status"], "APPLIED")
            one = self.source.refresh(self.key)
            self.assertEqual(self.send(link, replace(one, rsu="RSU-2"))["status"], "INVALID")
            row_key, record = one.records[0]
            outside = ((replace(row_key, subject="V02"), record),)
            self.assertEqual(self.send(link, replace(one, records=outside))["status"], "UNAUTHORIZED")
            normal = self.send(link, one)
            self.assertEqual((normal["status"], normal["present"]), ("APPLIED", 1))
            self.assertTrue(received.poll(2))
            pid, key, summary = received.recv()
            self.assertNotEqual(pid, os.getpid())
            self.assertEqual((key, summary), one.records[0])
            times = [normal[key] for key in ("ready", "prepared", "queued", "serialization_started",
                                             "serialized", "sent", "arrived", "authenticated", "decoded",
                                             "decoded_end", "admitted", "available", "read", "acknowledged")]
            self.assertEqual(times, sorted(times))
            self.assertEqual(self.send(link, one)["status"], "DUPLICATE")
            self.source.refresh(self.research)
            self.now = 2.
            self.assertEqual(self.send(link, self.source.refresh(self.key))["status"], "GAP")
            self.assertEqual(self.send(link, one)["status"], "STALE")
            repaired = self.send(link, self.source.snapshot(self.reader))
            self.assertEqual((repaired["status"], repaired["present"]), ("APPLIED", 2))
        self.assertEqual(link.worker_exitcode, 0)
        self.assertFalse(link._thread.is_alive())
        self.assertIsNotNone(link.stats)

    def test_slow_worker_limits_queue_and_serving_continues(self):
        control, engine = SimEngine(seed=14), SimEngine(seed=14)
        for sim in (control, engine):
            sim.set_scenario("combined")
        vehicle = next(v for v in engine.vehicles.values() if v.rsu)
        key = IntelligenceKey(vehicle.id, "serving")
        publisher = open_rsu_publisher(engine, vehicle.rsu, self.reader, (key,), expires_at=20.)
        entered, release = Event(), Event()
        with LoopbackPublisher(publisher.grant, capacity=1) as link:
            receive = link._channel.receive

            def delayed():
                entered.set()
                if not release.wait(2):
                    raise TimeoutError()
                return receive()

            with patch.object(link._channel, "receive", side_effect=delayed):
                message = publisher.snapshot(self.reader)
                first = self.enqueue(link, message)
                self.assertTrue(entered.wait(2))
                queued = self.enqueue(link, message)
                try:
                    self.assertIsNotNone(queued)
                    self.assertIsNone(self.enqueue(link, message))
                    self.assertEqual(link.failure, "QUEUE_FULL")
                finally:
                    release.set()
                with self.assertRaises(ProtocolError):
                    queued.result(timeout=6)
                self.assertTrue(first.done())
        self.assertEqual(link.worker_exitcode, 0)
        for _ in range(150):
            engine.step(.1)
            control.step(.1)
        self.assertEqual(engine.simulation_report(), control.simulation_report())


def _report_record(output, key, summary):
    output.send((os.getpid(), key, summary))
