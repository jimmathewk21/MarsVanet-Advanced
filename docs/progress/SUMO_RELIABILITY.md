# Native SUMO reliability checks

Checked 2026-11-11 on Windows with Eclipse SUMO **1.27.1** (`sumo.exe` and
`netconvert.exe` under `C:\Program Files (x86)\Eclipse\Sumo\bin`) and Python
3.12.7 (`C:\msys64\ucrt64\bin\python.exe`). SUMO runs headless through its
bundled TraCI tools. Generated network files live in temporary directories;
archived experiments and the application's `sumo/` directory are untouched.

Run the native checks from the repository root in PowerShell:

```powershell
$env:RUN_NATIVE_SUMO = '1'
& 'C:\msys64\ucrt64\bin\python.exe' -m unittest tests.native.test_sumo_native -v
Remove-Item Env:RUN_NATIVE_SUMO
```

The native suite ran six tests successfully. Three independent seed-14 engine
sessions lasted **60, 180 and 300 simulated seconds**; a second 60-second run
matched the first run's clock, handover count, packet count and route index at
the 60-second checkpoint. Every active vehicle's position, screen heading and
speed matched TraCI at each 0.1-second engine step. The engine and SUMO clocks
stayed within one step, V07 advanced along its SUMO route, and handovers occurred.
The test makes the built-in route planner, junction reservations and merge
resolver raise if SUMO mode calls them. Defense stages stayed NORMAL and
reputations stayed at 1 under the normal workload.

A modified temporary route gave V01 a 10-second departure and a single-edge
route. Native SUMO showed departure, route exhaustion and disappearance, then
accepted a new vehicle with the same ID at 60 seconds. The engine retained its
vehicle object and injected reputation value. A separate native handover run
held M2 stage, meter expiry, M3 reputation and configured rules constant while
SUMO movement produced RSU handovers.

The native disconnect test closed TraCI after 30 seconds. The next engine step
paused without committing a partial tick. A seeded reconnect replayed SUMO to
the paused clock, preserved the vehicle object and defense state, and stayed
paused until explicitly resumed. Unit tests also cover connection refusal and
an attempted resume before reconnect. To fall back, select **Built-in mobility**;
that intentionally starts a fresh run, consistent with other provider switches.

An extended native fault test injected an error **after SUMO advanced a step**,
an error during `getSpeed` for V07 **after earlier vehicles were read**, and
termination of the SUMO child launched by the test. Across three consecutive
disconnect/reconnect cycles, the engine did not commit the failed tick, change
traffic counters, or mark active vehicles absent. Each old TraCI connection
closed, its owned child process exited, and a new labeled connection resumed at
the paused clock. Vehicle identity, M2 stage/meter expiry, M3 reputation and
M1 rule configuration persisted. The test then resumed one successful tick.

A separate 60-second seed-27 run used a regenerated network with all road-edge
speed limits set to 16 m/s. All twelve vehicles appeared, handovers occurred,
and actual speeds stayed within TraCI's per-vehicle allowed speeds. A vehicle
may exceed the nominal edge limit because SUMO applies driver speed factors;
the check uses the reported allowed speed rather than assuming 16 m/s exactly.

Final checks: **6/6 native SUMO tests passed**; the default full Python suite
passed **147 tests, with the six opt-in native tests skipped**; JavaScript
passed **16/16 tests**; and `git diff --check` reported no whitespace errors.

These checks do not validate the browser's visual rendering, termination at
every possible point inside a TraCI operation, substantially different road
geometries, longer runs, or exact replay after arbitrary live TraCI edits. Reconnect assumes
the same seed and unmodified generated route inputs. SUMO supplies mobility;
wireless traffic and M1/M2/M3 policy enforcement remain software simulations.

Estimated extended SUMO integration completion: **about 95%**. Approximately
**1–3 engineering hours** remain for browser visual QA and broader
network/seed checks. This is an engineering estimate.
