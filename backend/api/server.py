"""Start the local visual VANET simulator on Windows, macOS or Linux.

No external Python packages, virtual machines, Mininet, Ryu or OVS required.
The traffic/control plane is a teaching simulation, not real OpenFlow.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import socket
import threading
import time
import webbrowser
from urllib.parse import parse_qs, urlparse

from backend.api import doubt_verification, m4_dashboard, stage5
from backend.api.m2_traffic import parse_settings, settings_flags, settings_view, traffic_view
from backend.core.engine import SimEngine
from backend.paths import FRONTEND, PROFILE_DB, ROOT as BASE, SETTINGS_PATH
from backend.security.stage5.models import Models, load_models
from backend.storage.trust_profiles import load_local_catalog
from research.synthetic_m4.scenarios import SCENARIOS as M4_SCENARIOS, begin_scenario

SETTINGS = SETTINGS_PATH
TRUST_DB = PROFILE_DB
UI_FILES = {
    "/": FRONTEND / "pages" / "index.html",
    "/index.html": FRONTEND / "pages" / "index.html",
    "/app.js": FRONTEND / "scripts" / "app.js",
    "/m2-traffic.js": FRONTEND / "scripts" / "m2-traffic.js",
    "/doubt-verification.js": FRONTEND / "scripts" / "doubt-verification.js",
    "/m4-verification.js": FRONTEND / "scripts" / "m4-verification.js",
    "/stage5.js": FRONTEND / "scripts" / "stage5.js",
    "/styles.css": FRONTEND / "styles" / "styles.css",
}
ENGINE = SimEngine()
M4_DEMO = None


class LocalHTTPServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can allow two HTTP servers to bind the same port.
    # Exclusive binding makes an occupied application port fail predictably.
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def load_profile():
    source = SETTINGS
    if source == SETTINGS_PATH and not source.exists():
        source = BASE / "VisualUnified" / source.name
    if not source.exists():
        return
    try:
        obj = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(obj, dict): raise ValueError("Profile must be a JSON object")
        config = obj.get("config", {})
        if not isinstance(config, dict): raise ValueError("Invalid stored configuration")
        candidate=SimEngine(seed=ENGINE.seed,mobility_model=ENGINE.mobility_model)
        candidate.set_config(config)
        rules = obj.get("rules", [])
        if not isinstance(rules, list): raise ValueError("Invalid stored rules")
        if len(rules)>100:raise ValueError('100 rules maximum')
        normalized=[ENGINE._validated_rule(rule,str(rule['id'])) for rule in rules]
        if len({r['id'] for r in normalized})!=len(normalized):raise ValueError('Duplicate rule IDs in saved profile')
        traffic = (parse_settings(obj["m2_traffic"], ENGINE.traffic_settings())
                   if "m2_traffic" in obj else None)
        verification = (doubt_verification.parse_settings(obj["doubt_verification"], ENGINE.verification_settings())
                        if "doubt_verification" in obj else None)
        m4 = (m4_dashboard.parse_settings(obj["m4_verification"], ENGINE.m4_settings(),
                                         verification or ENGINE.verification_settings())
              if "m4_verification" in obj else None)
        stage5_enabled = stage5.parse_settings(obj["stage5"]) if "stage5" in obj else None
        ENGINE.set_config(candidate.config)
        ENGINE.rules=normalized
        numbers = [int(r["id"].split("-")[-1]) for r in ENGINE.rules
                   if r["id"].startswith("rule-") and r["id"].split("-")[-1].isdigit()]
        ENGINE.next_rule = max(numbers, default=0) + 1
        if traffic is not None:
            ENGINE.configure_traffic_for_new_run(*traffic)
            ENGINE.next_traffic_settings = traffic
        if verification is not None:
            ENGINE.configure_verification_for_new_run(*verification)
            ENGINE.next_verification_settings = verification
        if m4 is not None:
            ENGINE.configure_m4_for_new_run(*m4)
            ENGINE.next_m4_settings = m4
        if stage5_enabled is not None:
            ENGINE.configure_stage5_for_new_run(stage5_enabled)
            ENGINE.next_stage5_enabled = stage5_enabled
        print(f"Loaded {len(ENGINE.rules)} user-configured flow rules")
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print(f"Warning: invalid controller_settings.json ({exc}); using defaults")
        fresh = SimEngine()
        ENGINE.set_config(fresh.config)
        ENGINE.rules = fresh.rules
        ENGINE.next_rule = fresh.next_rule


def save_profile():
    current = ENGINE.status()
    output = {"config": current["config"], "rules": current["rules"]}
    if ENGINE.next_traffic_settings is not None:
        output["m2_traffic"] = settings_flags(ENGINE.next_traffic_settings)
    if ENGINE.next_verification_settings is not None:
        output["doubt_verification"] = doubt_verification.settings_flags(ENGINE.next_verification_settings)
    if ENGINE.next_m4_settings is not None:
        output["m4_verification"] = m4_dashboard.settings_flags(ENGINE.next_m4_settings)
    if ENGINE.next_stage5_enabled is not None:
        output["stage5"] = {"enabled": ENGINE.next_stage5_enabled}
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    temp = SETTINGS.with_suffix(".json.tmp")
    temp.write_text(json.dumps(output, indent=2), encoding="utf-8")
    os.replace(temp, SETTINGS)


def run_engine(stop_event=None):
    stop_event = stop_event or threading.Event()
    previous = time.monotonic()
    while not stop_event.wait(.10):
        current = time.monotonic()
        dt = min(.25, current - previous)
        previous = current
        try:
            ENGINE.step(dt)
            if M4_DEMO is not None:
                with ENGINE.lock:
                    if M4_DEMO is not None:
                        M4_DEMO.advance(ENGINE)
        except Exception as exc:
            print(f"Simulation step error: {exc!r}", flush=True)
            with ENGINE.lock:
                if ENGINE.sumo_bridge:
                    ENGINE.set_mobility_mode('builtin')
                    ENGINE.running = False
                    ENGINE._event("MOBILITY", "SUMO connection lost; reset to built-in roads and paused", "warning")
                else:
                    ENGINE.running = False
                    ENGINE._event("SYSTEM", "Simulation error; paused (see console)", "danger")


class Handler(BaseHTTPRequestHandler):
    def _local_stage5_request(self):
        host = self.headers.get("Host")
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            allowed.update(("127.0.0.1", "localhost"))
        return host in allowed and self.headers.get("Origin") in (None, f"http://{host}")
    server_version = "MarsVanetVisual/1.0"

    def log_message(self, format_string, *args):
        # Avoid flooding terminal with routine polling requests.
        if not self.path.startswith("/api/state"):
            super().log_message(format_string, *args)

    def _headers(self, status: int, content_type: str, length: int):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def _json(self, value, status=200, attachment=None):
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if attachment:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        else:
            self._headers(status, "application/json; charset=utf-8", len(data))
        self.wfile.write(data)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Invalid request length") from None
        if length < 0 or length > 32768:
            raise ValueError("Request is too large")
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            raise ValueError("Content-Type must be application/json")
        try:
            value = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("Invalid JSON payload") from None
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object")
        return value

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        if path == "/api/state":
            params = parse_qs(url.query, keep_blank_values=True)
            for key, message in (("m2_vehicle", "Expected one selected M2 vehicle"),
                                 ("dv_vehicle", "Expected one selected doubt vehicle"),
                                 ("m4_vehicle", "Expected one selected M4 vehicle"),
                                 ("stage5_vehicle", "Expected one selected Stage 5 vehicle")):
                if key in params and (len(params[key]) != 1 or not 1 <= len(params[key][0]) <= 32):
                    return self._json({"error": message}, 400)
            if "m4_claim" in params and (len(params["m4_claim"]) != 1 or not 1 <= len(params["m4_claim"][0]) <= 84):
                return self._json({"error": "Expected one bounded M4 claim identity"}, 400)
            if "stage5_vehicle" in params and not self._local_stage5_request():
                return self._json({"error": "Stage 5 requires the local dashboard origin"}, 403)
            with ENGINE.lock:
                snapshot = ENGINE.status()
                if "m2_vehicle" in params:
                    snapshot["m2_traffic"] = traffic_view(
                        ENGINE, params["m2_vehicle"][0], params.get("m2_raw", [None])[0],
                        params.get("m2_sample", [None])[0],
                    )
                capture = (doubt_verification.capture_dashboard(ENGINE, params["dv_vehicle"][0])
                           if "dv_vehicle" in params else None)
                m4 = (m4_dashboard.capture_dashboard(ENGINE, params["m4_vehicle"][0], params.get("m4_claim", [None])[0])
                      if "m4_vehicle" in params else None)
                candidate = stage5.capture(ENGINE, params["stage5_vehicle"][0]) if "stage5_vehicle" in params else None
            if capture is not None:
                snapshot["doubt_verification"] = doubt_verification.dashboard_view(
                    capture, params.get("dv_doubt", [None])[0], params.get("dv_queue", [None])[0])
            if m4 is not None:
                snapshot["m4_verification"] = m4_dashboard.dashboard_view(m4, params.get("m4_token", [None])[0])
            if candidate is not None:
                snapshot["stage5"] = stage5.view(candidate)
            return self._json(snapshot)
        if path == '/api/m4/scenarios':
            return self._json({"scenarios": M4_SCENARIOS})
        if path == "/api/report":
            return self._json(ENGINE.simulation_report(), attachment="marsvanet-simulation-report.json")
        if path == '/api/flows':
            snapshot=ENGINE.status()
            return self._json({'flows':snapshot['flow_table'],'warnings':snapshot['rule_warnings']})
        if path == '/api/events':
            with ENGINE.lock:return self._json({'events':list(ENGINE.events),'limit':ENGINE.events.maxlen})
        filename = UI_FILES.get(path)
        if filename is None:
            return self._json({"error": "Not found"}, 404)
        try:
            content = filename.read_bytes()
        except OSError:
            return self._json({"error": "Missing UI asset"}, 500)
        self._headers(200, mimetypes.guess_type(str(filename))[0] or "text/plain", len(content))
        self.wfile.write(content)

    def do_POST(self):
        # Serialize mutations and their persisted snapshots as one operation.
        # Separate request threads must not race on controller_settings.json.tmp.
        with ENGINE.lock:
            return self._post_locked()

    def _post_locked(self):
        global M4_DEMO
        path = urlparse(self.path).path
        backup=None
        try:
            data = self._read_json()
            if path == '/api/policy-preview':
                return self._json(ENGINE.preview_packet(data))
            if path == '/api/rules-analyze':
                return self._json(ENGINE.analyze_rule(data))
            if path == '/api/m2/settings':
                settings = parse_settings(data, ENGINE.next_traffic_settings or ENGINE.traffic_settings())
                backup = {"next_traffic_settings": ENGINE.next_traffic_settings}
                ENGINE.next_traffic_settings = settings
                save_profile()
                return self._json(settings_view(ENGINE))
            if path == '/api/doubt/settings':
                settings = doubt_verification.parse_settings(
                    data, ENGINE.next_verification_settings or ENGINE.verification_settings())
                if not all(settings) and (ENGINE.next_m4_settings or ENGINE.m4_settings())[2] is not None:
                    raise ValueError("Turn off live M4 for the next run before disabling Stage 3")
                backup = {"next_verification_settings": ENGINE.next_verification_settings}
                ENGINE.next_verification_settings = settings
                save_profile()
                return self._json(doubt_verification.settings_view(ENGINE))
            if path == '/api/m4/settings':
                settings = m4_dashboard.parse_settings(data, ENGINE.next_m4_settings or ENGINE.m4_settings(),
                                                      ENGINE.next_verification_settings or ENGINE.verification_settings())
                backup = {"next_m4_settings": ENGINE.next_m4_settings}
                ENGINE.next_m4_settings = settings
                save_profile()
                return self._json(m4_dashboard.settings_view(ENGINE))
            if path == "/api/stage5/settings":
                if not self._local_stage5_request():
                    return self._json({"error": "Stage 5 requires the local dashboard origin"}, 403)
                enabled = stage5.parse_settings(data)
                backup = {"next_stage5_enabled": ENGINE.next_stage5_enabled}
                ENGINE.next_stage5_enabled = enabled
                save_profile()
                return self._json(stage5.settings(ENGINE))
            if path.startswith('/api/rules') or path == '/api/config':
                names=('config','rules','next_rule','vehicles','rsu_meter_buckets','events',
                       'event_sequence','flow_stats','last_decisions','m2_config','handover_times')
                backup={name:deepcopy(getattr(ENGINE,name)) for name in names}
            if path == "/api/scenario":
                result = ENGINE.set_scenario(data.get("scenario", "normal"), data.get("attacker"), data.get("victim"))
            elif path == "/api/run":
                if type(data.get("running")) is not bool: raise ValueError("running must be boolean")
                result = ENGINE.set_running(data["running"])
            elif path == "/api/speed":
                result = ENGINE.set_speed(data.get("factor"))
            elif path == "/api/reset":
                result = ENGINE.reset()
                M4_DEMO = None
            elif path == "/api/mobility":
                generation = ENGINE.traffic_generation
                result = ENGINE.set_mobility_mode(data.get("mode", "builtin"))
                if ENGINE.traffic_generation != generation:
                    M4_DEMO = None
            elif path == "/api/m4/scenario":
                M4_DEMO = begin_scenario(ENGINE, data.get("scenario"))
                result = ENGINE.status()
            elif path == "/api/config":
                result = ENGINE.set_config(data)
            elif path == "/api/rules":
                result = ENGINE.upsert_rule(data)
            elif path.startswith("/api/rules/") and path.endswith("/toggle"):
                rule_id = path.split("/")[3]
                current = next((r for r in ENGINE.status()["rules"] if r["id"] == rule_id), None)
                if current is None: raise ValueError("Unknown rule")
                current["enabled"] = not current["enabled"]
                result = ENGINE.upsert_rule(current, rule_id)
            elif path.startswith("/api/rules/"):
                rule_id = path.split("/")[3]
                result = ENGINE.upsert_rule(data, rule_id)
            elif path == "/api/rules-delete":
                result = ENGINE.delete_rule(data.get("id", ""))
            else:
                return self._json({"error": "Not found"}, 404)
            if path.startswith("/api/rules") or path == "/api/config":
                save_profile()
        except (ValueError, TypeError) as exc:
            if backup is not None:
                for name,value in backup.items():setattr(ENGINE,name,value)
            return self._json({"error": str(exc)}, 400)
        except OSError as exc:
            if backup is not None:
                for name,value in backup.items():setattr(ENGINE,name,value)
            print('Profile persistence error:',repr(exc),flush=True)
            return self._json({'error':'Profile save failed; controller update was rolled back.'},500)
        except Exception as exc:
            if backup is not None:
                for name,value in backup.items():setattr(ENGINE,name,value)
            print("Request error:", repr(exc), flush=True)
            return self._json({"error": "Internal error"}, 500)
        return self._json(result)


def main():
    parser = argparse.ArgumentParser(description="MarsVanet unified visual simulator")
    parser.add_argument("--port", default=8765, type=int, help="Local TCP port (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Don't open a browser tab")
    parser.add_argument("--stage5-models", action="append", default=[], metavar="FILE",
                        help="Load a validated optional Stage 5 model artifact. Repeat for distinct targets.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535: parser.error("Port must be 1–65535")
    try:
        server = LocalHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        parser.error(f"Could not start local server: {exc}")
    db_path = TRUST_DB
    legacy_db = BASE / "VisualUnified" / PROFILE_DB.name
    if db_path == PROFILE_DB and not db_path.exists() and legacy_db.is_file():
        db_path = legacy_db
    ENGINE.trust_catalog = load_local_catalog(db_path)
    if ENGINE.trust_catalog.problem:
        print(f"{ENGINE.trust_catalog.problem}. Using safe defaults.", flush=True)
    if args.stage5_models:
        if len(args.stage5_models) > 2:
            parser.error("At most two Stage 5 model artifacts are supported")
        forests, versions = {}, []
        for path in args.stage5_models:
            try:
                artifact = load_models(path)
                if any(forest.target in forests for forest in artifact.forests):
                    raise ValueError("Duplicate Stage 5 model target")
                forests.update((forest.target, forest) for forest in artifact.forests)
                versions.append(artifact.version)
            except (ValueError, OSError, TypeError) as exc:
                print(f"Stage 5 model unavailable ({exc}). Using deterministic candidates for that target.", flush=True)
        if forests:
            ENGINE.stage5_models = Models("+".join(versions), tuple(forests.values()))
    load_profile()
    stop_event = threading.Event()
    worker = threading.Thread(target=run_engine, args=(stop_event,), daemon=True,
                              name="vanet-simulation")
    worker.start()
    url = f"http://127.0.0.1:{args.port}"
    print("\n" + "=" * 63)
    print("  MARSNET / MarsVanet  •  Visual Unified SDN-VANET")
    print("  Open in your browser: " + url)
    print("  Press Ctrl+C to stop")
    print("  Mode: discrete-event network simulation (NOT real OpenFlow)")
    print("=" * 63 + "\n", flush=True)
    if not args.no_browser:
        threading.Timer(.7, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=.3)
    except KeyboardInterrupt:
        print("\nStopping MarsVanet...")
    finally:
        stop_event.set()
        worker.join(timeout=3)
        with ENGINE.lock:
            if ENGINE.sumo_bridge:
                ENGINE.sumo_bridge.close()
                ENGINE.sumo_bridge = None
        server.server_close()


if __name__ == "__main__":
    main()
