# MarsNet 2.0 — Phase 3 built-in mobility progress

Updated 2026-11-11. This is a deterministic teaching simulation, not a calibrated
collision-free traffic microsimulator. Network policy remains simulated; native
SUMO, M1/M2/M3 algorithms and the Phase 2 SDN Control Center are unchanged.

## Implemented

- Route arclengths are sampled once at startup to find where cars enter and leave
  the six signaled junctions, shared outer corners and crossings between straight
  or curved segments of different routes. A short-range claim allows
  one crossing route to occupy each zone at a time. Cars already inside clear it;
  close same-lane followers retain their approach before cross traffic takes over.
- Waiting approaches brake before the conflict zone. The signaled stop line moved
  from 24 m to 48 m before the junction centre; the existing 32 s signal cycle,
  all-red clearing rule, lane geometry, corner rounding, acceleration and normal
  3 m/s² braking target remain. A six-metre braking buffer aims to stop before
  the hard reservation boundary.
- Queued vehicles use wait age, estimated arrival time and stable vehicle ID to
  resolve ties. An owner keeps a junction claim until clear. If it leaves or its
  signal no longer permits entry, another eligible vehicle can proceed.
- Closely spaced zones form a directed graph of route acquisition order. Zones
  in a cycle share one claim, so a car cannot hold one zone while waiting for
  another in that cycle. The grouping is computed once per route configuration.
  The standard map has no such group, leaving its six signal phases unchanged.
- Different routes approaching a shared direction are sampled up to 45 m ahead.
  One vehicle yields before the merge; the existing geometric following rule then
  maintains longitudinal spacing. A pair claim prevents priority oscillation.
  If several pair claims form a wait cycle, only that cycle is reordered by
  conflict distance, wait age and vehicle ID, so a four-way merge can release.
- Claims and wait ages are internal to the built-in mobility run and clear on
  reset or mobility-provider change. Vehicle objects retain identity, handover,
  reputation and defense state during movement. Snapshot and HTTP schemas are
  unchanged; SUMO positions are never planned by this code.
- An exact same-lane starting pose elects the lower vehicle ID as leader. If
  different routes already occupy one zone, one pauses while the chosen owner
  leaves. These rules prevent further contention; an initial geometric overlap
  cannot be undone instantaneously.

## Verification

From the repository root on Windows:

```powershell
& "C:\msys64\ucrt64\bin\python.exe" -m unittest tests.regression.test_mobility -v
& "C:\msys64\ucrt64\bin\python.exe" -m unittest discover -s tests -v
node --test tests/frontend/test_dashboard_ui.js
```

Focused tests exercise perpendicular arrivals, a three-car queue, simultaneous
outer turns, custom midsegment crossings, two- and three-way merges, identical
starting poses, occupied-zone recovery, queued handovers, replay and reset. A 180-second
five-seed check on the twelve default cars asserts at least 14 m centre spacing,
bounded speed change and progress for every vehicle. These tests cover modeled
paths only; they do not prove safety for arbitrary road maps or loading.

The close-zone audit reproduced two separate 40 m zones where two cars each held
one claim and remained stopped for 30 simulated seconds. A three-zone, three-route
cycle also remained stopped. With shared claims, the two-zone test releases four
approaching cars within 60 simulated seconds, and the three-zone test releases
three cars within 60 seconds. Per-tick checks confirm one owner across each group,
at least 14 m centre separation, and bounded braking when the initial approach
provides stopping room. The two-zone run replays identically for seeds 1, 14 and 34.

Final stress cases used seeds 1, 14 and 34: four adjacent/overlapping zones with
four approaching cars for 100 simulated seconds; three- and four-way merges;
simultaneous turns and crossing movements; eight-car signal queues through a
signal change for 120 seconds; and three valid custom route layouts with shifted
crossings. Per-tick assertions check one owner per conflict group, at least 14 m
centre separation, bounded speed changes when stopping distance is available,
and eventual progress. A four-way merge initially left a directed pair-claim
cycle and stopped all four cars for 50 seconds for seeds 1 and 14. Its regression
failed before the cycle correction and passes afterward. A 120-second combined
M2/M3 replay checks the same defense stages, reputation, packet totals and
queued RSU handovers across two identical seed-14 runs. These are finite,
deterministic checks, not a proof for every custom route or seed.
On Windows, the focused mobility suite passed 29 tests, the complete Python suite
passed 140 tests, the JavaScript suite passed 16 tests, and `git diff --check`
reported no whitespace errors.

## Remaining limitations and estimate

The current zone model is conservative: it can hold a nonconflicting approach
while another car clears. The merge check samples points at five-metre intervals
and does not model continuous vehicle footprints, lane changes, occlusions,
pedestrians, collision dynamics, or every custom route geometry. Very close
custom zones are grouped only when sampled entry order forms a cycle within the
configured proximity limit; unmodeled crossings, merge interactions, and extreme
layouts still need separate validation. At unusual initial overlaps, high-speed
starts too close to a merge, or abrupt controller edits, a hard distance cap may still stop
a car faster than the normal braking target. Rendered car icons are larger than
physical vehicle footprints. Native SUMO uses its own movement logic.

Estimated Phase 3 completion: **about 94%** of the requested built-in conflict
handling. Approximately **2–4 engineering hours** remain for continuous
swept-path checks, broader generated-layout checks, and browser visual QA.
This is an engineering estimate, not a measured runtime or performance result.
