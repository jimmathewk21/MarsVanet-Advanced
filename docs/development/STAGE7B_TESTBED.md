# Stage 7B native Linux testbed preparation

**Execution status on 14 December 2026.** The authorized full clone exists and
its powered-off isolation settings are verified. Guest boot and native
qualification are pending at the 6 GiB available-host-memory gate. Execution
started from verified clean `903e9f3`, the direct successor of the preparation
checkpoint `cbff3ad`. It matched the local `origin/main` tracking reference.
Stage 6 remains [conditionally closed](../research/STAGE6_CLOSURE.md).

## Execution checkpoint

**Current schedule.** Native qualification is temporarily deferred and remains
incomplete. Preserve the powered-off clone without changes. The host-memory
gate and guest procedure below apply when the user directs native qualification
to resume. The [Windows-first roadmap](STAGE7_ROADMAP.md#platform-gates-and-revised-execution-order)
defines work that can proceed independently.

| Check | Observed result |
| --- | --- |
| Source and full clone | The owner-session VirtualBox registry confirmed `Ubuntu-SDN-VANET-Old-but-Matching` was powered off. VirtualBox 7.2.22 r175245 created `MarsNet-Stage7-Testbed` in `B:/MarsNet-Stage7-Testbed` using `clonevm "Ubuntu-SDN-VANET-Old-but-Matching" --name=MarsNet-Stage7-Testbed --basefolder=B:/ --mode=machine --register`. The clone's VDI was verified as a standalone base medium (`Parent UUID: base`). The source configuration SHA-256, source disk size and source disk last-write timestamp matched before and after the operation. |
| Allocation and storage | Verified 4 vCPUs, 4096 MiB RAM and a powered-off VM. The inherited dynamic VDI is 51,200 MiB logical capacity with 13,467 MiB on disk. `B:` is a fixed NTFS volume. Available space went from 83.51 GiB before cloning to 70.36 GiB afterward. No disk resize was required for this checkpoint. |
| Configured isolation | Verified NIC slots 1–8 are `none`, with zero enabled adapters or port forwards. Removed both inherited machine shared-folder mappings and verified zero remain. Shared clipboard, clipboard file transfer, drag-and-drop, VRDE and the USB controllers were disabled on the clone. Guest routes, listener bindings and runtime traffic containment still require verification after boot. |
| Host boot gate | Pre-clone samples showed 0.86–0.97 GiB RAM available and 34.7% CPU utilization. After configuration, three samples showed 1.93–1.97 GiB RAM available out of 15.69 GiB and 22.7% CPU utilization. The final recheck was 1.64 GiB available. The required 6 GiB gate blocked starting the guest. These are host readings collected over short sample windows. |
| Guest and native measurements | No boot, guest login, guest dependency inventory, package installation or native test ran. Installed versions, controller-to-switch handshake, wired and wireless reachability, SUMO/TraCI and guest CPU, memory and network baselines remain unmeasured. Proposed versions in the matrix below are preparation inputs. |
| Recovery | No new snapshot was taken. Resume from the existing powered-off clone. Take a bounded recovery snapshot after authorized guest setup and before native tests, subject to the documented storage margin. Preserve the source VM. |

The current approval covers this one clone and its guest-only qualification.
Recheck host memory, CPU and disk before boot, then verify the clone remains
isolated and start only `MarsNet-Stage7-Testbed`. If the boot gate passes and
console login cannot be completed using an existing authorized access mechanism,
ask the user to sign in. Resume the runbook at guest inventory. No second clone,
fresh VM or Stage 7C implementation is authorized. The historical host inventory
and setup alternatives below retain the preparation rationale.

## Host inventory and recommended allocation

| Item | Read-only finding |
| --- | --- |
| Windows and CPU | Windows 11 AMD64 build 26300. Intel Core i5-13450HX, 10 physical cores and 16 online logical processors. A one-second CPU sample was 37.9% busy. This is a point-in-time reading. |
| Memory | 15.69 GiB usable. Windows and VirtualBox initially reported about 0.94 GiB available. Follow-up Windows samples were 0.64–0.82 GiB available at 94–95% load. The host has insufficient current headroom even for a 4 GiB guest. |
| Disk | Fixed volumes at inspection were `B:` 83.51 GiB free of 300.00 GiB and `C:` 79.69 GiB free of 629.26 GiB. The existing project VM files are on `C:`. Actual storage placement and headroom must be reconfirmed before cloning, downloading or taking snapshots. |
| VirtualBox and virtualization | Installed VirtualBox 7.2.22 r175245 and running `VBoxSup`. `VBoxManage list hostinfo` reports hardware virtualization and nested paging support. Windows user-mode firmware-virtualization and SLAT flags both returned false, the VBS configuration flag was enabled, and `vmcompute` was running. Those observations do not establish which backend a guest can use. CIM returned access denied. An authorized cold boot and its VirtualBox log are the remaining effective virtualization check. |
| Existing VirtualBox VMs | The Windows owner's VirtualBox registry contains `Ubuntu-SDN-VANET-Old-but-Matching` and `Ubuntu-SDN-VANET`. The tool account's separate registry listed no registered/running VMs or DVDs. That inventory does not establish owner-session running state or access from the automation account. Neither guest was opened or booted. |
| Ubuntu 24.04 reuse candidate | `Ubuntu-SDN-VANET-Old-but-Matching` has an Ubuntu 24 LTS profile, 4 vCPUs, 8 GiB RAM, one enabled NAT adapter, no NAT forwarding entries and two configured shared folders. Its VDI is 13.15 GiB on disk. The configured Ubuntu 24.04.4 desktop ISO is missing at its recorded path. The attached VirtualBox Guest Additions media is present. Installed guest versions, guest free space and health remain unverified. |
| Other VM and media | `Ubuntu-SDN-VANET` has an Ubuntu 25 profile, 4 vCPUs, 8 GiB RAM, one enabled NAT adapter and an 8.69 GiB VDI. The auxiliary unattended-install media is present. No reusable Ubuntu installation ISO was found in the scoped Downloads, project, or attached-media inventory. Profile labels do not prove installed OS versions. |
| Other Linux options | System32 WSL listed no installed distributions. The available `ssh` client does not establish an authorized remote Linux host. No other authorized accessible Linux target was identified. Windows SUMO 1.27.1 and `netconvert` remain available for local mobility validation. |

**Reuse first.** If the owner identifies `Ubuntu-SDN-VANET-Old-but-Matching` as
the approved source, use a disposable full clone of its powered-off state, or
an already designated disposable copy. Verify that the owner session sees it
powered off. Keep the source disk and configuration intact. Before booting the
copy, remove inherited shared folders from the copy, disconnect all adapters,
and disable clipboard, drag-and-drop, remote display, USB pass-through and port
forwarding. Inventory installed packages through the guest console first. Reuse
qualified components and record their versions. A fresh Ubuntu 24.04 Server
guest is a fallback only under separate user approval.

| Allocation | Recommendation and budget |
| --- | --- |
| Pilot CPU and RAM | Start with **4 vCPUs and 4 GiB RAM** for a headless wired/wireless smoke, on one guest at a time. Recheck at least 6 GiB available before that boot, allowing 2 GiB host margin. Use the proposed **8 GiB guest** only if measurement requires it and at least 10 GiB is available before boot. These are planning thresholds for this 16 GiB host, not VirtualBox minimums. Avoid host swapping and record host and guest load during qualification. |
| Disk | Use a **60 GB-class dynamic VDI** for the fresh guest (`61440` MiB in VirtualBox if using a 60 GiB slider value). A reused copy may retain its existing logical capacity if `df` shows enough space for the tuple and artifacts. Reserve **25–35 GiB of host growth or copy space** for a headless base, packages and one working snapshot, plus about 3.8 GiB for the installer if needed. These are estimates and snapshots can grow with writes. Keep at least 20 GiB host free throughout and recheck before each snapshot or export. |
| Workload | One Ryu instance, one OVS backbone, two emulated APs and three stations for initial qualification. Start with one bounded benign same- and cross-AP smoke. Keep the [pilot budget](../architecture/STAGE7_DISTRIBUTED_NETWORK.md#provisional-performance-and-resource-budgets) of up to three matched short runs, at most 3 minutes and 100 MiB of diagnostics per run once the baseline is stable. |

## Dependency compatibility matrix

Published versions and resolved source commits below are **qualification inputs**.
No row has been qualified on the target guest. Retain a coherent existing tuple
when it passes the same gates and can be reproduced. For a clean build, resolve
Ubuntu packages against an exact signed Noble archive snapshot and record the
resolved package versions. Pin source commits, input hashes and Python package
versions, then replay offline from approved cached artifacts or the guest image.

| Dependency | Candidate to qualify | Pin and validation evidence |
| --- | --- | --- |
| Ubuntu and kernel | Ubuntu Server 24.04.5 AMD64 for a fresh guest, with the Noble GA kernel as the initial server choice. For reuse, start with the installed supported Noble kernel. | Verify the image's signed checksums. Record `/etc/os-release`, `uname -r`, kernel image and modules package versions. Keep the exact kernel/module ABI across qualification and replay. [Official media](https://releases.ubuntu.com/noble/) · [Ubuntu kernel guidance](https://ubuntu.com/kernel/docs/reference/hwe-kernels/) |
| `mac80211_hwsim`, wireless stack | Matching stock guest kernel modules, `cfg80211`, `mac80211`, `iw`, `hostapd` and `wpasupplicant`. | Probe module file or built-in status, load on the guest only, record synthetic radios, associations and active interfaces. Never attach a physical wireless adapter to this topology. Prior crashed runs showed stale radio/interface state. [Linux wireless documentation](https://wireless.docs.kernel.org/en/latest/en/users/drivers/mac80211_hwsim.html) · [Repository history](../../research/baselines/Methodology2/CONNECTIVITY_FIX.md) |
| Mininet and Mininet-WiFi | Noble packaged Mininet (`2.3.0-1.1` release) for the independent wired smoke. For WiFi, test the existing pair first or use Mininet-WiFi `90c2d1df56fe11aa49ef07cf86fd166e842e8761` with its Noble-compatible Mininet core `6eb8973c0bfd13c25c244a3871130c5e36b5fbd7` plus the WiFi source's matching patch for a clean candidate. | Record source archives, patch hash, `mnexec`, actual Python import paths and tool versions. Keep the WiFi core on an explicit import path to avoid mixing it with packaged Mininet. The existing topology uses stock WiFi link behavior. `wmediumd` is optional unless a later admitted radio profile requires it. Candidate `63e9fc995cfb260065c7a0d4c2b14f715f224436` if needed, with its build dependencies and hash. [Noble Mininet](https://launchpad.net/ubuntu/noble/+source/mininet) · [Mininet-WiFi source and installer](https://github.com/intrig-unicamp/mininet-wifi/blob/90c2d1df56fe11aa49ef07cf86fd166e842e8761/util/install.sh) · [Core revision](https://github.com/mininet/mininet/commit/6eb8973c0bfd13c25c244a3871130c5e36b5fbd7) |
| OVS and OpenFlow | Noble `openvswitch-switch`/`openvswitch-common`, kernel OVS datapath, OpenFlow **1.3** on every bridge. Noble release started in OVS 3.3. | Record package versions, `ovs-vsctl --version`, datapath and `ovs-ofctl -O OpenFlow13` output. Confirm negotiated protocol, DPID, ofports, switch connection and meter capabilities. Meter support and barrier acknowledgements alone do not prove applied packet treatment. [Noble OVS](https://launchpad.net/ubuntu/noble/+source/openvswitch) · [OpenFlow support](https://docs.openvswitch.org/en/stable/topics/openflow/) |
| Python and Ryu | Use Noble system Python 3.12 for the app and tests (`>=3.10`) and a dedicated Python environment for the controller. Prefer the existing Ryu build if provenance and all startup gates pass. The upstream candidate is `d6cda4f427ff8de82b94c58aa826824a106014c2`. It reports 4.34 and differs from the PyPI 4.34 release. | Record exact commit, interpreter, dependencies and launcher. The upstream source still has an old setuptools build hook. The source launcher below avoids this build path while running Ryu itself. Verify loopback startup and actual OF1.3 handshake, then import each historical adapter in its intended context. Ryu is unmaintained upstream. A framework replacement is out of scope. [Ryu status](https://github.com/faucetsdn/ryu/blob/master/README.rst) · [Build hook](https://github.com/faucetsdn/ryu/blob/d6cda4f427ff8de82b94c58aa826824a106014c2/ryu/hooks.py) |
| Eventlet and Ryu Python dependencies | Test Eventlet `0.41.4` as a modern-Python candidate with the pinned Ryu source, plus `msgpack`, `netaddr`, `oslo.config`, `ovs` bindings, `packaging`, `routes`, `six`, `tinyrpc` and `WebOb`. This is an explicit compatibility candidate, because Ryu's upstream development requirements include older Eventlet and pip pins. | Freeze the exact transitive package tuple and test imports, CLI, handshake and adapter loads together. Older Ryu sources can fail importing `ALREADY_HANDLED`. The pinned source guards that reference for recent Eventlet. Keep system Python, pip and setuptools intact and retain Ryu. [Ryu WSGI source](https://github.com/faucetsdn/ryu/blob/d6cda4f427ff8de82b94c58aa826824a106014c2/ryu/app/wsgi.py) · [Upstream compatibility report](https://github.com/faucetsdn/ryu/issues/180) · [Eventlet candidate](https://pypi.org/project/eventlet/0.41.4/) |
| SUMO, `netconvert`, TraCI | Install Noble `sumo` and `sumo-tools` from the same snapshot. Noble release lists SUMO `1.18.0+dfsg-3build5`. Use the matching bundled tools through `SUMO_HOME`. Windows SUMO evidence used 1.27.1 and cannot qualify this tuple. | Record both binary versions, tool package versions and the import path, then run the pinned repository test. Change SUMO and TraCI together if the Noble pair lacks a required feature, recording the reason and new provenance. [Noble SUMO](https://launchpad.net/ubuntu/noble/+source/sumo) · [SUMO TraCI documentation](https://eclipse.dev/sumo/docs/TraCI/Interfacing_TraCI_from_Python.html) |
| Other repository dependencies | `pyproject.toml` declares no Python runtime packages for the portable app. Guest-only inputs include Mininet tools, iproute2, `iputils-ping`, `tcpdump`, `time`, and the pinned WiFi import dependencies. Historical application adapters use Ryu and their own sibling modules. | Record actual dependency closures. Run from a transferred source snapshot. Omit browser packages, ML dependencies, unrelated wireless modes and tooling not needed for first qualification. [Project package metadata](../../pyproject.toml) · [Native runner](../../research/benchmarks/README.md) |

## Isolation and required authorization

| Boundary | Rule |
| --- | --- |
| Windows owner and operator | The user authorized the named full clone, its resource limits, temporary NAT for dependency downloads, guest-only `sudo`, virtual NIC configuration and recovery snapshots. A replacement or additional VM requires separate authorization. The owner can use VirtualBox Manager for operations that require the owner session. Windows administrative changes, firmware/VBS changes, driver installs and host networking changes lie outside the authorized scope. |
| Guest provisioning | Use one ordinary per-VM NAT adapter temporarily while installing from verified sources. Disable port forwards and avoid listening test services while connected. Disable inherited sharing, clipboard and drag-and-drop. Transfer only an approved read-only MarsVanet-Advanced source bundle and testing inputs, with a hash. Exclude credentials, host directories, original MarsVanet and held-out material from the transfer. If an existing image has sensitive contents, require an owner-provided sanitized disposable copy or use the fresh path. |
| Experimental network | Power off the VM and disable/disconnect NAT before test execution. For the one-VM scope all segments are guest-internal Mininet namespaces, OVS lab bridges, simulated AP radios and guest loopback. No physical/bridged or host-only uplink, forwarded ports, lab ingress from the Windows host, default route to an external network, or physical radio pass-through. A later multi-VM test would need separate authorization and an isolated VirtualBox Internal Network with no gateway or NAT. |
| Access and capabilities | Use guest console access. Bind the Ryu OpenFlow and optional WSGI listener to guest loopback. Use user permissions for the controller and Python checks. Reserve guest `sudo` for approved package/module, namespace and OVS operations. Keep only scoped test artifacts and scrub sensitive fields before transfer. |

VirtualBox NAT permits outbound access and can expose host loopback to a guest.
The experimental boundary therefore relies on disabling that adapter during lab
work. Before every restart from a snapshot, recheck NIC modes, no forwarding rules,
the guest routing/forwarding state and listener bind addresses. [Oracle networking](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/networkingdetails.html)

## Qualification sequence after approval

### 1. Prepare one disposable guest

1. Recheck available memory, disk and owner-side VM state. If the owner confirms
   reuse, use VirtualBox Manager **Clone → Full Clone → Current machine state**
   from the powered-off Ubuntu 24 LTS candidate. Assign a new VM name and MAC
   addresses. Apply the isolation settings to the copy before first boot. Keep
   the original untouched. In the guest console read `/etc/os-release`, `uname -r`,
   `df -h /`, `dpkg-query -W`, and the selected app/controller versions. Preserve a
   reproducible working tuple where it passes the later checks.
2. Only if a fresh VM receives separate authorization, obtain `ubuntu-24.04.5-live-server-amd64.iso`,
   `SHA256SUMS` and `SHA256SUMS.gpg` from the Noble release page. Use Canonical's
   image verification procedure and trusted signing keyring. The published SHA-256
   for that file is `97f3d7ffb032c3eb3b23d2c8be9cc76e60c2c1f2c0146ba5ba9fe01cafae0fd8`.
   A local `Get-FileHash -Algorithm SHA256 -LiteralPath <ISO path>` checks the
   bytes after signature verification. In VirtualBox Manager create the headless
   Ubuntu 64-bit guest with the allocated vCPUs, RAM and dynamic VDI. Attach the
   verified ISO, choose manual minimal Server installation and the default GA
   kernel, and use a local guest account. Leave optional SSH/server components
   disabled. Detach installation media after shutdown. [Signed sums](https://releases.ubuntu.com/noble/SHA256SUMS) · [Canonical verification procedure](https://documentation.ubuntu.com/security/software-integrity/image-verification/)
3. At first cold boot, record the VirtualBox backend from the guest's `VBox.log`
   and actual CPU count/memory from the console. A boot failure, insufficient host
   memory or unexpected host-level dependency is a blocker. Stop and record the
   error. The existing Windows hypervisor/security configuration stays in place.

### 2. Resolve only the missing guest dependencies

Use a new working directory under the approved guest account, for example
`$HOME/marsnet-stage7b`, with `src`, `bin`, `venvs` and dated artifact directories.
Copy in the exact MarsVanet-Advanced source bundle. Record its verified input
commit and SHA-256 in the manifest. The repo uses the standard library for the
portable app, so no global pip installation is needed. In the commands below
`LAB` is this absolute guest directory and `ARTIFACTS` is a new output directory
under it. Run shell steps from the guest console in a failure-stopping shell.

```bash
set -euo pipefail
export LAB="$HOME/marsnet-stage7b"
export ARTIFACTS="$LAB/artifacts/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$LAB/src" "$LAB/bin" "$LAB/venvs" "$LAB/artifacts"
mkdir "$ARTIFACTS"
```

Use the same `LAB` and `ARTIFACTS` values in the second console.

For a fresh guest (or to fill missing pieces), authorize controlled NAT and
Noble `main` and `universe` packages from the official signed sources. One
candidate snapshot is `20261213T000000Z`. Resolve and review the simulated
transaction before installing anything. A reused guest keeps its working
packages. Record when its initial state differs from the snapshot. Record the
actual snapshot, kernel and `dpkg-query` output rather than guessing package patch
levels. [Ubuntu Snapshot Service](https://snapshot.ubuntu.com/)

```bash
stage7_snapshot=20261213T000000Z
stage7_packages=(mininet openvswitch-switch openvswitch-common
  python3-venv python3-matplotlib python3-numpy python3-requests python3-six
  sumo sumo-tools iproute2 iputils-ping iw rfkill wireless-tools hostapd
  wpasupplicant tcpdump time curl ca-certificates patch)
sudo apt update --snapshot "$stage7_snapshot"
apt --simulate install --snapshot "$stage7_snapshot" --no-install-recommends \
  "${stage7_packages[@]}"
sudo apt install --snapshot "$stage7_snapshot" --no-install-recommends \
  "${stage7_packages[@]}"
```

Use the same snapshot for `linux-modules-extra-$(uname -r)` only if required
modules are absent and that exact ABI package is available. If a guest kernel
change is required, agree it, install the matching signed module set, reboot and
re-run the preflight. Do not mix modules from different kernels. Install optional
build tools or `wmediumd` only if a selected topology needs them. If using
`wmediumd`, build the pinned source within the guest and record `make` inputs and
hashes. Current topology qualification does not require that optional daemon.

For missing WiFi or Ryu components, acquire the pinned source archives from
`https://codeload.github.com/<owner>/<repo>/tar.gz/<full-commit>` during the
installation window. Save SHA-256 and extracted directory names. For the WiFi
candidate, use source directories `$LAB/src/mininet-wifi` and `$LAB/src/mininet`
for the two pins above. Review the WiFi tree's `util/mininet-patches/mininet.patch`
and use its upstream `-p0` strip count from the **disposable Mininet source**.
Keep `/usr/bin/mn` and packaged `mnexec` for the standalone wired check. Test
the source-patched Python core with the actual helper and tool paths in the
wireless check. Do not fall through to another Mininet installation on import
failure.

```bash
patch --dry-run -d "$LAB/src/mininet" -p0 < \
  "$LAB/src/mininet-wifi/util/mininet-patches/mininet.patch"
patch -d "$LAB/src/mininet" -p0 < \
  "$LAB/src/mininet-wifi/util/mininet-patches/mininet.patch"
/usr/bin/python3 -m venv --system-site-packages "$LAB/venvs/wifi"
"$LAB/venvs/wifi/bin/python" -m pip install --report "$ARTIFACTS/wifi-install.json" \
  FlightRadarAPI Pillow bitstring skyfield
PYTHONPATH="$LAB/src/mininet-wifi:$LAB/src/mininet" \
  "$LAB/venvs/wifi/bin/python" -B -c \
  'import mininet, mn_wifi; from mn_wifi.net import Mininet_wifi; from mn_wifi.node import OVSKernelAP; print(mininet.__file__, mn_wifi.__file__)'
```

The WiFi source imports some ancillary packages even for its fixed topology.
The import check is the gate for qualifying this source pair. No aviation or
other remote services are used in the workload. Keep the working historical
pair if its versions and behavior can be reproduced. Reserve installation for
the specific missing inputs. The general upstream installer can refetch sources
and change the system Python or OVS installation.

For a missing Ryu installation use pinned source extracted as `$LAB/src/ryu`.
The source launcher below invokes the actual Ryu manager with an isolated
Python interpreter and avoids the legacy installation hook. It is local to the
guest. An existing qualified `ryu-manager` can take its place.

```bash
/usr/bin/python3 -m venv "$LAB/venvs/ryu"
"$LAB/venvs/ryu/bin/python" -m pip install --report "$ARTIFACTS/ryu-install.json" \
  'eventlet==0.41.4' msgpack netaddr oslo.config ovs packaging routes six tinyrpc WebOb
cat > "$LAB/bin/ryu-manager" <<'EOF'
#!/bin/sh
set -eu
lab_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
export PYTHONPATH="$lab_root/src/ryu"
exec "$lab_root/venvs/ryu/bin/python" -B -c 'from ryu.cmd.manager import main; main()' "$@"
EOF
chmod 0755 "$LAB/bin/ryu-manager"
"$LAB/bin/ryu-manager" --help
```

After import qualification, run `pip check` and `pip freeze --local` in each
venv and retain the install reports and APT manifest. Transitive Python versions
first resolve on the authorized guest. The initial commands produce candidate
versions that still need qualification. Cache the exact distributions or wheels,
including any locally built wheels and their build inputs. Record their hashes
and confirm offline reinstall into a fresh equivalent venv from the cache or
record the approved guest snapshot as the reproduction boundary. Take a clean
powered-off snapshot after disabling NAT and confirming the guest settings.

### 3. Verify the isolated kernel, OVS and controller

With NAT disconnected and no lab uplink, inspect all interfaces, routes and guest
forwarding. The following probes do not send traffic to the documentation
addresses. Both route lookups should be unreachable. Fail the qualification if
there is a route to external targets, an unexpected attached NIC or a default
route. Check host-side NIC and port-forward settings independently.

```bash
ip -brief address
ip -4 route show table all
ip -6 route show table all
ip route get 192.0.2.1
ip -6 route get 2001:db8::1
sysctl net.ipv4.ip_forward net.ipv6.conf.all.forwarding
uname -r
modinfo mac80211_hwsim
modinfo openvswitch
sudo modprobe openvswitch
sudo modprobe mac80211_hwsim
iw phy
sudo systemctl is-active openvswitch-switch
sudo ovs-vsctl --timeout=5 show
ovs-vsctl --version
ovs-ofctl --version
```

The route lookups are expected to return a nonzero status, so run them as
individual checks. If a default route survives, or forwarding is enabled beyond
the lab design, stop and repair only the approved guest configuration before
starting services. Start OVS in the guest if its package service is present and
inactive (`sudo systemctl start openvswitch-switch`). Record the effective kernel
datapath and radio count. A failed module or unexpected stale topology is a stop
condition. Use the disposable snapshot boundary for recovery.

Run the controller as an ordinary guest user in a separate console until each
probe finishes. Keep its log and observe the 180-second time bound for one
attempt. Before the wiring smoke, confirm the actual listener is `127.0.0.1:6653`
and any WSGI listener also binds to loopback. [Ryu command options](https://ryu.readthedocs.io/en/stable/parameters.html)

```bash
timeout --signal=TERM --kill-after=5s 180s "$LAB/bin/ryu-manager" \
  --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 \
  --wsapi-host 127.0.0.1 ryu.app.simple_switch_13 2>&1 | tee "$ARTIFACTS/ryu-wired.log"
```

From a second console, check `ss -lnt '( sport = :6653 or sport = :8080 )'` and
then run the guest-only wired smoke. While a test topology exists, record
`sudo ovs-ofctl -O OpenFlow13 show <lab-bridge>`,
`sudo ovs-ofctl -O OpenFlow13 meter-features <lab-bridge>`, and
`sudo ovs-vsctl --columns=target,is_connected list Controller`. These commands
target runner-owned bridges only. Stop on a mismatch and preserve evidence for
diagnosis under the required protocol.

```bash
sudo /usr/bin/time -v /usr/bin/mn --topo single,2 \
  --switch ovs,protocols=OpenFlow13 --controller remote,ip=127.0.0.1,port=6653 \
  --test pingall
```

Stop the wired controller gracefully and start a fresh loopback controller for
the wireless case, with a distinct log. From the transferred MarsVanet-Advanced
root, run the following benign fixed-topology qualification. For an existing
WiFi installation, substitute its qualified interpreter and omit the candidate
source `PYTHONPATH` override. The checked-in adapter validates DPIDs, OpenFlow
version, intended wired and radio ports and association. The smoke verifies
receiver reachability independently. Keep the console output and capture OVS
status while the topology is present.

```bash
sudo env PYTHONPATH="$LAB/src/mininet-wifi:$LAB/src/mininet" \
  /usr/bin/time -v "$LAB/venvs/wifi/bin/python" -B - <<'PY'
from research.benchmarks.mininet_topology import create_topology, start_topology

handles = create_topology(controller_ip='127.0.0.1', controller_port=6653)
try:
    start_topology(handles)
    if not handles.net.waitConnected(timeout=10):
        raise SystemExit('OVS controller connection was not confirmed')
    source = handles.stations['sta1']
    for peer in ('sta2', 'sta3'):
        target = handles.spec['stations'][peer]['ip'].split('/')[0]
        output, errors, status = source.pexec(['ping', '-n', '-c', '5', '-W', '2', target])
        print(peer, output, errors, flush=True)
        if status:
            raise SystemExit(f'benign reachability failed for {peer}')
finally:
    handles.net.stop()
PY
```

The default common topology has `sta1` and `sta2` on AP1, and `sta3` on AP2.
Count loss and note startup/ARP effects explicitly even when `ping` exits
successfully. Qualify sustained healthy reachability in both cases and reject
unexplained loss or port/association mismatch. Test each historical controller
by starting it separately from the working directory selected by the existing
`controller_command` mapping, with the same explicit loopback binds and no
workload. From the project root, the following prints the resolved directory
and application for each smoke. Use the application in place of
`ryu.app.simple_switch_13` and launch from the corresponding directory.

```bash
/usr/bin/python3 -B - <<'PY'
from pathlib import Path
from research.benchmarks.live_trial import controller_command

for name in ('methodology1', 'methodology2', 'methodology3'):
    arguments, directory = controller_command(Path.cwd(), name, 'ryu-manager', 6653)
    print(name, directory, arguments[-1])
PY
```

Record distinct logs and stop each owned process before the next.
Historical adapter imports and listening establish startup only. Defense and
meter behavior with traffic belong to the authorized 7C validation scope.

### 4. Verify MarsNet and record the bounded baseline

Run these from the transferred project root as the ordinary guest user. Confirm
the imported TraCI location is the approved tools tree or the separately pinned
matching package. The test selector uses the existing native SUMO handover case.

```bash
export SUMO_HOME=/usr/share/sumo
sumo --version
netconvert --version
PYTHONPATH="$SUMO_HOME/tools" /usr/bin/python3 -B -c 'import traci; print(traci.__file__)'
/usr/bin/python3 -B -m research.benchmarks.compatibility
/usr/bin/python3 -B -m unittest discover -s tests/integration/benchmarks -q
RUN_NATIVE_SUMO=1 /usr/bin/python3 -B -m unittest \
  tests.native.test_sumo_native.NativeSumoIntegrationTests.test_native_handovers_do_not_reset_defense_state -v
```

If the native SUMO selection is skipped or fails, keep that qualification open.
The Linux benchmark compatibility command is a source analysis, and SUMO tests
mobility/provider behavior. Neither substitutes for a successful Mininet-WiFi
smoke or for native policy parity. [SUMO tools path](https://eclipse.dev/sumo/docs/Basics/Basic_Computer_Skills.html)

For the benign baseline, retain source hash, guest image/clone ID, VirtualBox
backend, enabled NICs, memory and CPU allocation, kernel/module versions, signed
package snapshot, WiFi/Ryu source and patch hashes, venv/package versions, OVS
version/protocol, switch ports, actual associations, controller startup logs and
`ping` counts and RTTs. Use guest `/usr/bin/time -v` for per-command wall/CPU and
peak RSS and separately record controller/OVS resource samples. Report the
clock and timing boundary, losses, failed attempts and actual sample counts.
Do not combine ICMP RTT, simulator ticks and publication timing. A healthy
smoke verifies wired, same-AP and cross-AP connectivity and bare OF1.3 setup.
There is no remote intelligence transport under test in 7B. Do not run Stage 6
experiments, broad workload trials or comparative defense experiments here.

### 5. Snapshot, recovery and acceptance

1. Stop only the runner-owned network and controller. Confirm their listeners,
   interfaces and bridges are gone and retain logs before powering off. If a
   partial topology cannot be cleaned safely, use the disposable guest's clean
   saved state after owner approval rather than clearing host or unrelated state.
2. Preserve powered-off snapshots for the offline provisioned state and, after
   the successful bounded smoke and cleanup, the qualified state. Record snapshot
   identity and any difference in dependencies. Inspect NIC modes after restore
   and before every test. Retain qualification artifacts outside a rollback
   snapshot using a user-approved offline transfer. Do not export credentials,
   VM disk images or raw captures into the repository.
3. Mark 7B native qualification complete only with an authorized isolated guest,
   reproducible version/manifest record, kernel/radio and OVS checks, controller
   startup evidence, wired and wireless reachability, the SUMO/TraCI probe and
   bounded measured baseline. Record unsupported combinations and any remaining
   subsystem gap. A package install, profile name or static check alone leaves
   native readiness open.

## Resume and portable work

When the user directs native qualification to resume, make at least 6 GiB of
host RAM available for the existing 4 GiB clone. Once the gate passes, Codex can
boot the configured clone, inventory guest versions, prepare the dependency
ledger, run the bounded authorized checks and record results. If a guest login
requires the owner, ask the owner to sign in without sharing credentials.
Host-level configuration and original VM changes require separate authorization.

With separate scope approval, 7C portable policy seams and mock tests, 7D
schema/authorization/cache fixtures and 7E loopback instrumentation can proceed
independently of native qualification. This preparation has started none of
those implementations. [Roadmap](STAGE7_ROADMAP.md)
