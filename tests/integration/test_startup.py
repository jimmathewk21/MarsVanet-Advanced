"""Exercise the root entry point from two working directories."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.error import URLError
from urllib.request import Request, urlopen

from backend.paths import ROOT, FRONTEND


class StartupTests(unittest.TestCase):
    def start(self, cwd, state_dir):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        # Run the real entry point and server while isolating persistent data.
        startup = f"""
import importlib.abc, runpy, sys
from pathlib import Path
sys.path.insert(0, {str(ROOT)!r})
class BlockOptional(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if (fullname.split('.')[0] in ('ryu', 'mininet', 'mn_wifi', 'ovs', 'traci', 'sumolib')
                or fullname in ('backend.security.rsu_worker_group', 'backend.security.intelligence_transport',
                                'backend.core.handover', 'backend.core.rsu_recovery')):
            raise AssertionError('Unexpected optional import: ' + fullname)
sys.meta_path.insert(0, BlockOptional())
from backend.api import server
server.SETTINGS = Path({str(state_dir / 'controller_settings.json')!r})
server.TRUST_DB = Path({str(state_dir / 'trust_profiles.sqlite3')!r})
sys.argv = ['main.py', '--port', '{port}', '--no-browser']
runpy.run_path({str(ROOT / 'main.py')!r}, run_name='__main__')
"""
        child = subprocess.Popen(
            [sys.executable, '-B', '-c', startup], cwd=cwd,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(self.stop, child)
        base = f'http://127.0.0.1:{port}'
        for _ in range(100):
            if child.poll() is not None:
                self.fail(f'App startup exited with {child.returncode} from {cwd}')
            try:
                with urlopen(base + '/api/state', timeout=.3) as response:
                    return child, base, json.load(response)
            except (URLError, TimeoutError):
                time.sleep(.05)
        self.fail(f'App did not serve a snapshot from {cwd}')

    @staticmethod
    def stop(child):
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=10)

    def test_root_and_other_cwd_serve_assets_and_reopen_saved_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            state_dir = tmp / 'state'
            first, base, state = self.start(ROOT, state_dir)
            try:
                self.assertEqual(len(state['vehicles']), 12)
                for url, path in [
                    ('/', FRONTEND / 'pages/index.html'),
                    ('/app.js', FRONTEND / 'scripts/app.js'),
                    ('/styles.css', FRONTEND / 'styles/styles.css'),
                ]:
                    with urlopen(base + url, timeout=3) as response:
                        self.assertEqual(response.read(), path.read_bytes())
                request = Request(base + '/api/config', b'{"trust_mode":"adaptive"}',
                                  {'Content-Type': 'application/json'})
                with urlopen(request, timeout=3) as response:
                    self.assertEqual(json.load(response)['config']['trust_mode'], 'adaptive')
            finally:
                self.stop(first)
            second, _, state = self.start(tmp, state_dir)
            try:
                self.assertEqual(state['config']['trust_mode'], 'adaptive')
                self.assertTrue(any(v['adaptive_trust']['synthetic'] for v in state['vehicles']))
                self.assertTrue((state_dir / 'trust_profiles.sqlite3').is_file())
            finally:
                self.stop(second)

    def test_main_and_compatibility_cli_help_from_other_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            for entry in ('main.py', 'VisualUnified/run.py'):
                with self.subTest(entry=entry):
                    result = subprocess.run(
                        [sys.executable, '-B', str(ROOT / entry), '--help'],
                        cwd=tmp, capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn('--no-browser', result.stdout)
