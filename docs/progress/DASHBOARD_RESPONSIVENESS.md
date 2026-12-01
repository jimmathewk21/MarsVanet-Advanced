# Dashboard responsiveness audit — 2026-11-12

The sidebar combined equal flexible panel sizing with hidden overflow; lower
controls could be clipped when the available height was smaller than their
content. Scenario and inspector panels now use natural height and page scrolling.
Desktop content uses the available width with smaller gutters. Toolbars and demo
steps wrap; narrow screens retain stacked layouts. Browser visual verification
is pending because the browser automation host was unavailable.

Two sources of unnecessary frontend work were confirmed by inspection:

- Every event update rebuilt three lists, including both hidden timelines. At
  full history this constructed 365 event rows (5 + 180 + 180). Overview now
  constructs only five rows, and unchanged visible lists retain their DOM.
  Changing tabs or event filters refreshes the appropriate list. Backend evidence
  and the existing 180-event controller history are unchanged.
- The traffic chart redrew on every map frame although its history changes much
  less often. A dirty flag now requests a chart draw on history, tab or window
  changes. A deterministic five-second Node harness runs 125 map frames and six
  chart draws; the previous loop drew both canvases on all 125 frames. Hidden
  documents skip rendering. This is a call-count result, not browser FPS evidence.

Polling already schedules its next request only after the current request
finishes, at a 450 ms delay. Initialization registers controls once; reset does
not create another poll or animation loop. No accumulating timer or listener
defect was found. Events, packet effects, motion traces and chart history already
have bounded retention. The changes add only a three-entry event render cache
and one history fingerprint.

A seed-14 combined-attack backend check ran 180 simulated seconds at 0.1-second
steps, calling status after every step. Mean step/status time in the first 100
samples was 1.80/0.63 ms; in the last 100 it was 2.30/0.86 ms. The final window
contained 3,929 outcomes, 180 events and five flow counters. This single run did
not reproduce a severe backend stall and is not a controlled before/after
benchmark. Backend mobility, packet accounting and defense logic were not changed.

Validation: `node --test tests/frontend/test_dashboard_ui.js` covers event DOM retention,
chart scheduling, hidden-document rendering and layout declarations, alongside
the existing interaction tests. Run Python tests with
`python -m unittest discover -s tests -q` from the repository root.

Remaining: browser layout checks at desktop/laptop/mobile widths, sustained DOM
and heap profiling, and interaction timing at 1x and higher speeds. No claim is
made that these finite checks identify every cause of the reported slowdown.
Estimated dashboard completion: 90%; approximately 2–4 engineering hours remain
for visual verification and sustained browser profiling.

## Stage 2D follow-up

The M2 Traffic Intelligence tab uses the existing state polling loop and
updates stable DOM cells. Chrome validation and payload measurements for the
M2 view are recorded in the [Stage 2D integration guide](../methodologies/M2_DASHBOARD_INTEGRATION.md).

## Stage 3D Doubt & Verification

The tab uses the existing 450 ms serial state poll and only requests detail
while visible. Chrome 158 on Windows showed no horizontal page overflow at
320, 390, 1024, or 1440 px. The shared selection updated the view in 545 ms.
During a 30-second run at 4× speed, Chrome recorded 61 state requests
(2.03 Hz) and 61 panel renders totaling 13.0 ms, with a 0.60 ms maximum.
The panel went from 187 to 182 elements. The page's post-collection JavaScript
heap went from 1.51 to 1.65 MiB during this short sample. Browser FPS was
unavailable. In the 12-vehicle backend benchmark, the projection added a
median 3,182 bytes per opt-in response and took 0.386 ms at p95. Procedures
and full measurements are in the
[Stage 3D methodology](../methodologies/DOUBT_VERIFICATION_DASHBOARD.md).

## Stage 4F M4 Hybrid Verification

M4 uses the same serial state poll, requests selected details only while
visible and reuses unchanged content through a token. Chrome 158 on Windows
showed no horizontal overflow at 320, 390, 1024 or 1440 CSS px. Shared
selection responded in 530 ms. During a 30.003-second window at 4×, the
simulation advanced 120.173 seconds across 62 state polls (2.066 Hz).
The 62 panel renders totaled 3.2 ms with a 0.20 ms maximum. The panel
remained at 289 DOM elements. Post-GC heap went from 1,549,040 to
1,642,348 bytes over the short sample. FPS and long-duration heap behavior
are unmeasured. A completed projection added 5,627 bytes, or 1,253 with a
matching token. Its assembly and encoding p95 was 340.5 µs. The added
capture under lock was 91.9 µs at p95. The
[Stage 4F methodology](../methodologies/M4_DASHBOARD_AND_SCENARIOS.md#performance-and-regression)
records the disabled, active and saturated cases.
