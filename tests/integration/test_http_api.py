import json
import threading
import tempfile
import sys
import os
import subprocess
from unittest.mock import patch
from contextlib import closing, redirect_stderr
import io
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import unittest
from urllib.parse import urlencode
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from backend.api import server as run


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.old_engine, self.old_settings = run.ENGINE, run.SETTINGS
        self.old_m4_demo, run.M4_DEMO = run.M4_DEMO, None
        self.settings_dir = tempfile.TemporaryDirectory()
        run.ENGINE = run.SimEngine()
        run.SETTINGS = Path(self.settings_dir.name) / 'controller_settings.json'

    def tearDown(self):
        run.ENGINE, run.SETTINGS = self.old_engine, self.old_settings
        run.M4_DEMO = self.old_m4_demo
        self.settings_dir.cleanup()

    @classmethod
    def setUpClass(cls):
        cls.server=run.LocalHTTPServer(('127.0.0.1',0),run.Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.port=cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, method,path,payload=None,content_type='application/json'):
        client=HTTPConnection('127.0.0.1',self.port,timeout=5)
        data=json.dumps(payload).encode() if payload is not None else None
        client.request(method,path,body=data,headers={'Content-Type':content_type})
        r=client.getresponse()
        body=r.read(); status=r.status; ctype=r.getheader('Content-Type')
        client.close()
        return status,body,ctype

    def test_static_assets(self):
        for path in ['/','/styles.css','/app.js','/m2-traffic.js','/doubt-verification.js','/m4-verification.js','/stage5.js']:
            status,body,ctype=self.request('GET',path)
            self.assertEqual(status,200)
            self.assertGreater(len(body),100)

    def test_dashboard_scope_and_response_headers(self):
        local = f'http://localhost:{self.port}'
        for method, path, headers, wanted in (
            ('GET', '/api/report', {'Host': f'localhost:{self.port}', 'Origin': local}, 200),
            ('GET', '/api/state', {'Host': 'outside.invalid'}, 403),
            ('GET', '/api/state', {'Origin': 'https://outside.invalid'}, 403),
            ('GET', '/', {'Sec-Fetch-Site': 'cross-site'}, 403),
            ('POST', '/api/run', {'Origin': 'null'}, 403),
            ('POST', '/api/run', {'Referer': 'https://outside.invalid/'}, 403),
        ):
            with self.subTest(method=method, path=path, headers=headers):
                with self.connection() as client:
                    headers = dict(headers, **{'Content-Type': 'application/json'})
                    client.request(method, path, body=b'{"running":false}' if method == 'POST' else None,
                                   headers=headers)
                    response = client.getresponse()
                    self.assertEqual(response.status, wanted)
                    self.assertEqual(response.getheader('X-Frame-Options'), 'DENY')
                    self.assertEqual(response.getheader('Cross-Origin-Resource-Policy'), 'same-origin')
                    self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                    self.assertIsNone(response.getheader('Access-Control-Allow-Origin'))
                    response.read()
        self.assertTrue(run.ENGINE.running)
        self.assertFalse(run.SETTINGS.exists())
        with self.connection() as client:
            client.request('POST', '/api/run', b'{"running":false}',
                           {'Host': f'localhost:{self.port}', 'Origin': local, 'Sec-Fetch-Site': 'same-origin',
                            'Content-Type': 'application/json'})
            self.assertEqual(client.getresponse().status, 200)
        self.assertFalse(run.ENGINE.running)

    def test_bounded_request_data_validation(self):
        for body in (b'{"running":true,"running":false}', b'{"running":NaN}',
                     b'{"running":1e999}', b'[' * 1200 + b']' * 1200, b' ' * 32769):
            with self.subTest(size=len(body)):
                with self.connection() as client:
                    client.request('POST', '/api/run', body, {'Content-Type': 'application/json'})
                    response = client.getresponse()
                    self.assertEqual(response.status, 400)
                    self.assertIn('error', json.loads(response.read()))
        self.assertEqual(self.request('GET', '/api/state?' + '&'.join(f'v{i}=1' for i in range(33)))[0], 400)
        self.assertTrue(run.ENGINE.running)

    def test_post_body_read_and_response_do_not_hold_engine_lock(self):
        read, write = threading.Event(), threading.Event()
        accept_body, send_response = threading.Event(), threading.Event()
        original_read, original_json = run.Handler._read_json, run.Handler._json

        def paused_read(handler):
            read.set()
            if not accept_body.wait(2):
                raise TimeoutError
            return original_read(handler)

        def response(handler, *args, **kwargs):
            if handler.command == 'POST':
                write.set()
                send_response.wait(2)
            return original_json(handler, *args, **kwargs)

        with patch.object(run.Handler, '_read_json', paused_read), patch.object(run.Handler, '_json', response):
            with self.connection() as client:
                client.request('POST', '/api/run', b'{"running":false}', {'Content-Type': 'application/json'})
                try:
                    self.assertTrue(read.wait(2))
                    self.assertTrue(run.ENGINE.lock.acquire(timeout=.5))
                    run.ENGINE.lock.release()
                    accept_body.set()
                    self.assertTrue(write.wait(2))
                    self.assertTrue(run.ENGINE.lock.acquire(timeout=.5))
                    run.ENGINE.lock.release()
                    self.assertEqual(self.request('GET', '/api/state')[0], 200)
                finally:
                    accept_body.set()
                    send_response.set()
                self.assertEqual(client.getresponse().status, 200)

    def test_dashboard_slots_are_bounded_and_released(self):
        class SingleSlotServer(run.LocalHTTPServer):
            request_limit = 1

        with SingleSlotServer(('127.0.0.1', 0), run.Handler) as server:
            with patch.object(ThreadingHTTPServer, 'process_request') as dispatch, \
                    patch.object(ThreadingHTTPServer, 'process_request_thread') as complete, \
                    patch.object(server, 'shutdown_request') as refuse:
                address = ('127.0.0.1', 0)
                first, rejected, third = object(), object(), object()
                server.process_request(first, address)
                server.process_request(rejected, address)
                refuse.assert_called_once_with(rejected)
                dispatch.assert_called_once_with(first, address)
                server.process_request_thread(first, address)
                complete.assert_called_once_with(first, address)
                server.process_request(third, address)
                self.assertEqual(dispatch.call_args.args, (third, address))
                server.process_request_thread(third, address)

    def connection(self):
        return closing(HTTPConnection('127.0.0.1', self.port, timeout=5))

    def test_stage5_opt_in_local_scope_reset_and_persistence(self):
        path = '/api/state?stage5_vehicle=V01'
        plain = json.loads(self.request('GET', '/api/state')[1])
        start = json.loads(self.request('GET', path)[1])
        selected = start.pop('stage5')
        self.assertEqual(start, plain)
        self.assertFalse(selected['settings']['enabled'])
        self.assertIsNone(selected['candidate'])
        self.assertEqual(self.request('POST', '/api/stage5/settings', {'enabled': 1})[0], 400)
        status, body, _ = self.request('POST', '/api/stage5/settings', {'enabled': True})
        self.assertEqual((status, json.loads(body)), (200, {'enabled': False, 'next_run': True}))
        saved = run.SETTINGS.read_bytes()
        with patch.object(run, 'save_profile', side_effect=OSError('fixture persistence failure')):
            self.assertEqual(self.request('POST', '/api/stage5/settings', {'enabled': False})[0], 500)
        self.assertTrue(run.ENGINE.next_stage5_enabled)
        self.assertEqual(run.SETTINGS.read_bytes(), saved)
        self.request('POST', '/api/reset', {})
        live = json.loads(self.request('GET', path)[1])['stage5']
        self.assertTrue(live['settings']['enabled'])
        self.assertGreater(live['generation'], selected['generation'])
        self.assertEqual(live['candidate']['confidence'], 0)
        self.assertNotIn('10.0.0.1', json.dumps(live))
        client = HTTPConnection('127.0.0.1', self.port)
        try:
            client.request('GET', path, headers={'Origin': 'https://example.invalid'})
            self.assertEqual(client.getresponse().status, 403)
        finally:
            client.close()
        run.ENGINE = run.SimEngine()
        run.load_profile()
        self.assertTrue(run.ENGINE.next_stage5_enabled)
        self.assertIsNotNone(run.ENGINE.stage5)

    def traffic_state(self, vehicle="V07", **tokens):
        query = urlencode(dict(m2_vehicle=vehicle, **tokens))
        status, body, _ = self.request('GET', f'/api/state?{query}')
        self.assertEqual(status, 200)
        return json.loads(body)

    def doubt_state(self, vehicle="V07", **tokens):
        query = urlencode(dict(dv_vehicle=vehicle, **tokens))
        status, body, _ = self.request('GET', f'/api/state?{query}')
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_m4_projection_is_opt_in_and_observational(self):
        defaults = json.loads(self.request('GET', '/api/state')[1])
        response = json.loads(self.request('GET', '/api/state?m4_vehicle=V01')[1])
        view = response.pop('m4_verification')
        self.assertEqual(response, defaults)
        self.assertEqual(view['schema'], 'marsnet.m4.dashboard.v1')
        self.assertFalse(view['settings']['active']['live'])
        self.assertEqual(view['body']['sessions'], [])
        self.assertEqual(self.request('GET', '/api/report')[1], self.request('GET', '/api/report?m4_vehicle=V01')[1])
        token = view['token']
        self.assertNotIn('body', json.loads(self.request('GET', f'/api/state?m4_vehicle=V01&m4_token={token}')[1])['m4_verification'])
        self.assertEqual(self.request('GET', '/api/state?m4_vehicle=V01&m4_vehicle=V02')[0], 400)
        self.assertEqual(self.request('GET', '/api/state?m4_vehicle=V01&m4_claim=a&m4_claim=b')[0], 400)

    def test_m4_settings_dependencies_defer_apply_reload_and_rollback(self):
        requested = {'application': True, 'collection': True, 'live': True, 'method': 'unweighted'}
        self.assertEqual(self.request('POST', '/api/m4/settings', requested)[0], 400)
        self.assertEqual(self.request('POST', '/api/doubt/settings', {'observer': True, 'scheduler': True})[0], 200)
        self.assertEqual(self.request('POST', '/api/m4/settings', dict(requested, application=False))[0], 400)
        self.assertEqual(self.request('POST', '/api/m4/settings', dict(requested, method='unknown'))[0], 400)
        status, body, _ = self.request('POST', '/api/m4/settings', requested)
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)['active']['live'])
        self.assertEqual(json.loads(body)['next_run'], requested)
        self.assertEqual(self.request('POST', '/api/doubt/settings', {'observer': False, 'scheduler': False})[0], 400)
        saved = run.SETTINGS.read_bytes()
        with patch.object(run, 'save_profile', side_effect=OSError('fixture rollback')):
            self.assertEqual(self.request('POST', '/api/m4/settings', dict(requested, live=False))[0], 500)
        self.assertEqual(run.SETTINGS.read_bytes(), saved)
        self.request('POST', '/api/reset', {})
        self.assertEqual(run.ENGINE.live_verification_settings.method.value, 'unweighted')
        self.assertIsNone(run.ENGINE.traffic_evidence)
        run.ENGINE = run.SimEngine()
        run.load_profile()
        self.assertIsNotNone(run.ENGINE.live_verification)
        self.assertEqual(run.ENGINE.live_verification_settings.method.value, 'unweighted')

    def test_m4_explicit_scenario_route_starts_fresh_run_only_with_prerequisites(self):
        self.assertEqual(self.request('POST', '/api/m4/scenario', {'scenario': 'active'})[0], 400)
        self.request('POST', '/api/doubt/settings', {'observer': True, 'scheduler': True})
        self.request('POST', '/api/m4/settings', {'application': True, 'collection': True,
                                                 'live': True, 'method': 'grouped_quality_weighted'})
        self.assertEqual(self.request('GET', '/api/m4/scenarios')[0], 200)
        generation = run.ENGINE.traffic_generation
        for name in ('low_doubt', 'capacity', 'missing'):
            self.assertEqual(self.request('POST', '/api/m4/scenario', {'scenario': name})[0], 400)
            self.assertEqual(run.ENGINE.traffic_generation, generation)
        status, body, _ = self.request('POST', '/api/m4/scenario', {'scenario': 'active'})
        self.assertEqual(status, 200)
        self.assertNotIn('m4_verification', json.loads(body))
        self.assertGreater(run.ENGINE.traffic_generation, generation)
        run.ENGINE.set_config({'loss_probability': 0})
        for _ in range(6):
            run.ENGINE.step(.1)
            run.M4_DEMO.advance(run.ENGINE)
        view = json.loads(self.request('GET', '/api/state?m4_vehicle=V01')[1])['m4_verification']
        self.assertEqual(view['body']['outcomes'][0]['disposition'], 'CORROBORATED')
        self.assertEqual(view['body']['outcomes'][0]['query_count'], 1)
        self.request('POST', '/api/reset', {})
        self.assertIsNone(run.M4_DEMO)
        self.assertEqual(run.ENGINE.verification_scheduler.settings.claim_authorities, ())

    def test_doubt_projection_opt_in_default_contract_and_tokens(self):
        default = json.loads(self.request('GET', '/api/state')[1])
        selected = self.doubt_state()
        stage3 = selected.pop('doubt_verification')
        self.assertEqual(selected, default)
        self.assertEqual(stage3['settings']['active'], {'observer': False, 'scheduler': False})
        self.assertIsNone(stage3['doubt_token'])
        self.assertIsNone(stage3['queue_token'])
        self.assertEqual(stage3['parameters']['elevated_threshold'], .70)
        self.assertEqual(self.request('GET', '/api/state?dv_vehicle=V07&dv_vehicle=V01')[0], 400)
        self.assertEqual(self.request('GET', '/api/report')[1], self.request('GET', '/api/report?dv_vehicle=V07')[1])

        self.request('POST', '/api/doubt/settings', {'observer': True, 'scheduler': True})
        self.request('POST', '/api/reset', {})
        current = self.doubt_state()['doubt_verification']
        self.assertIsNone(current['doubt']['behavioral_doubt'])
        self.assertEqual(current['queue']['pending'], [])
        self.assertEqual(current['budget']['global_used'], 0)
        tokens = dict(dv_doubt=current['doubt_token'], dv_queue=current['queue_token'])
        self.assertNotIn('doubt', self.doubt_state(**tokens)['doubt_verification'])
        self.assertNotIn('queue', self.doubt_state(**tokens)['doubt_verification'])
        self.assertEqual(self.doubt_state('V01', **tokens)['doubt_verification']['doubt']['vehicle'], 'V01')
        self.request('POST', '/api/reset', {})
        fresh = self.doubt_state(**tokens)['doubt_verification']
        self.assertGreater(fresh['generation'], current['generation'])
        self.assertNotEqual(fresh['doubt_token'], current['doubt_token'])
        self.assertNotEqual(fresh['queue_token'], current['queue_token'])

    def test_doubt_settings_commit_at_new_run_and_rollback_on_save_failure(self):
        on, off = {'observer': True, 'scheduler': True}, {'observer': False, 'scheduler': False}
        status, body, _ = self.request('POST', '/api/doubt/settings', on)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), dict(active=off, next_run=on))
        self.assertEqual(json.loads(run.SETTINGS.read_text())['doubt_verification'], on)
        self.assertEqual(self.request('POST', '/api/doubt/settings', dict(on, observer=False))[0], 400)
        with patch.object(run, 'save_profile', side_effect=OSError('simulated disk failure')):
            self.assertEqual(self.request('POST', '/api/doubt/settings', off)[0], 500)
        self.assertEqual(self.doubt_state()['doubt_verification']['settings']['next_run'], on)
        self.request('POST', '/api/reset', {})
        current = self.doubt_state()['doubt_verification']
        self.assertEqual(current['settings']['active'], on)
        self.assertEqual(current['prerequisites']['m2'],
                         {'collection': False, 'preprocessing': False, 'evidence': False})
        run.ENGINE = run.SimEngine()
        run.load_profile()
        self.assertEqual(self.doubt_state()['doubt_verification']['settings']['active'], on)
        self.request('POST', '/api/doubt/settings', off)
        self.assertEqual(self.doubt_state()['doubt_verification']['settings']['active'], on)
        self.request('POST', '/api/reset', {})
        self.assertEqual(self.doubt_state()['doubt_verification']['settings']['active'], off)

    def test_m2_projection_preserves_default_state_and_report(self):
        plain = json.loads(self.request('GET', '/api/state')[1])
        opted_in = self.traffic_state()
        traffic = opted_in.pop('m2_traffic')
        self.assertEqual(opted_in, plain)
        self.assertEqual(traffic['sample_status'], 'collection_disabled')
        self.assertNotIn('raw', traffic)
        self.assertNotIn('sample', traffic)
        self.assertEqual(self.traffic_state('unknown')['m2_traffic']['sample_status'], 'vehicle_unavailable')
        self.assertEqual(self.request('GET', '/api/state?m2_vehicle=V07&m2_vehicle=V01')[0], 400)
        self.assertEqual(self.request('GET', '/api/report')[1],
                         self.request('GET', '/api/report?m2_vehicle=V07')[1])

    def test_m2_settings_persist_and_apply_only_on_new_run(self):
        all_on = dict(collection=True, preprocessing=True, evidence=True)
        all_off = dict.fromkeys(all_on, False)
        status, body, _ = self.request('POST', '/api/m2/settings', all_on)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), dict(active=all_off, next_run=all_on))
        self.assertEqual(json.loads(run.SETTINGS.read_text())['m2_traffic'], all_on)
        self.assertEqual(self.request('POST', '/api/m2/settings', dict(all_on, collection=False))[0], 400)
        with patch.object(run, 'save_profile', side_effect=OSError('simulated disk failure')):
            self.assertEqual(self.request('POST', '/api/m2/settings', all_off)[0], 500)
        self.assertEqual(self.traffic_state()['m2_traffic']['settings']['next_run'], all_on)

        self.request('POST', '/api/reset', {})
        initial = self.traffic_state()['m2_traffic']
        self.assertEqual(initial['settings']['active'], all_on)
        self.assertEqual(initial['sample_status'], 'awaiting_observation')
        short = initial['raw']['windows']['short']['outgoing']
        self.assertEqual(short['packets'], 0)
        self.assertIsNone(short['packets_per_second'])
        self.assertIsNone(short['packet_size_mean_bytes'])

        self.request('POST', '/api/m2/settings', all_off)
        self.assertEqual(self.traffic_state()['m2_traffic']['settings']['active'], all_on)
        run.ENGINE = run.SimEngine()
        run.load_profile()
        self.assertEqual(self.traffic_state()['m2_traffic']['settings']['active'], all_off)

    def test_m2_structured_projection_and_conditional_poll(self):
        self.request('POST', '/api/m2/settings', dict(collection=True, preprocessing=True, evidence=True))
        self.request('POST', '/api/reset', {})
        for _ in range(50):
            run.ENGINE.step(.1)
        initial = self.traffic_state()['m2_traffic']
        sample = initial['sample']
        self.assertEqual(sample['evidence_schema'], 'marsnet.m2.evidence.v1')
        self.assertEqual(sample['window'], 'medium')
        self.assertEqual(sample['vehicle'], 'V07')
        self.assertIn('CONTEXT_TRANSITION', sample['reason_codes'])
        self.assertEqual(sample['heuristic_codes'], [])
        self.assertEqual(set(initial['raw']['windows']), {'short', 'medium', 'long'})
        self.assertEqual(sample['features'][0]['unit'], 'packets/s')

        for _ in range(150):
            run.ENGINE.step(.1)
        snapshot = self.traffic_state()
        current = snapshot.pop('m2_traffic')
        self.assertEqual(snapshot, json.loads(self.request('GET', '/api/state')[1]))
        baseline = current['sample']['baseline']
        self.assertEqual(baseline['scope'], 'global')
        self.assertIn('GLOBAL_BASELINE_FALLBACK', current['sample']['reason_codes'])
        self.assertEqual(baseline['age_seconds'], current['sample']['window_end'] - baseline['updated_at'])
        self.assertGreater(current['sample']['reference_statistics']['outgoing_pps']['count'], 0)
        self.assertTrue({'attacker', 'victim', 'scenario'}.isdisjoint(current))
        tokens = dict(m2_raw=current['raw_token'], m2_sample=current['sample_token'])
        unchanged = self.traffic_state(**tokens)['m2_traffic']
        self.assertNotIn('sample', unchanged)
        self.assertNotIn('raw', unchanged)
        selected = self.traffic_state('V11', **tokens)['m2_traffic']
        self.assertEqual(selected['sample']['vehicle'], 'V11')
        self.request('POST', '/api/reset', {})
        reset = self.traffic_state(**tokens)['m2_traffic']
        self.assertGreater(reset['generation'], current['generation'])
        self.assertIsNone(reset['sample_token'])
        self.assertEqual(reset['raw']['time'], 0)

    def test_m2_preprocessing_can_be_viewed_with_evidence_disabled(self):
        self.request('POST', '/api/m2/settings', dict(collection=True, preprocessing=True, evidence=False))
        self.request('POST', '/api/reset', {})
        for _ in range(50):
            run.ENGINE.step(.1)
        sample = self.traffic_state('V01')['m2_traffic']['sample']
        self.assertEqual(sample['baseline']['selection'], 'insufficient_reference')
        self.assertEqual(sample['feature_schema'], 'marsnet.m2.preprocessing.v1')
        self.assertNotIn('evidence_schema', sample)
        self.assertNotIn('reason_codes', sample)
        self.assertIsNone(run.ENGINE.traffic_evidence)

    def test_live_state_contract(self):
        status,body,_=self.request('GET','/api/state')
        self.assertEqual(status,200)
        state=json.loads(body)
        for key in ['vehicles','rsus','rules','runtime_policies','history','stats','events','mobility_mode']:
            self.assertIn(key,state)

    def test_adaptive_trust_mode_config_persists_and_exports_evidence(self):
        code, body, _ = self.request('POST', '/api/config', {
            'trust_mode': 'adaptive', 'trust_recovery_rate': .04, 'trust_confidence_gain': .2,
        })
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)['vehicles'][0]['adaptive_trust']['classification'], 'PROVISIONAL')
        run.ENGINE = run.SimEngine()
        run.load_profile()
        self.assertEqual(run.ENGINE.config['trust_recovery_rate'], .04)
        code, body, _ = self.request('GET', '/api/report')
        self.assertEqual(code, 200)
        report = json.loads(body)
        self.assertEqual(report['config']['trust_mode'], 'adaptive')
        self.assertEqual(len(report['adaptive_trust']['catalog']), 2)
        self.assertEqual(len(report['adaptive_trust']['vehicles']), 12)

    def test_scenario_and_report_export(self):
        status,body,_=self.request('POST','/api/scenario',{'scenario':'combined','attacker':'V07','victim':'V02'})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['scenario'],'combined')
        status,body,ctype=self.request('GET','/api/report')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['metadata']['mode'],'simulation')

    def test_rule_post_and_toggle(self):
        data={'label':'API rule','source':'V07','traffic':'UDP_FLOOD','rsu':'*',
              'priority':950,'action':'DROP','enabled':True}
        status,body,_=self.request('POST','/api/rules',data)
        self.assertEqual(status,200)
        rid=next(r['id'] for r in json.loads(body)['rules'] if r['label']=='API rule')
        status,body,_=self.request('POST',f'/api/rules/{rid}/toggle',{})
        self.assertEqual(status,200)
        r=next(r for r in json.loads(body)['rules'] if r['id']==rid)
        self.assertFalse(r['enabled'])
        self.request('POST','/api/rules-delete',{'id':rid})

    def test_error_paths(self):
        status,body,_=self.request('POST','/api/config',{'base_pps':-123})
        self.assertEqual(status,400)
        status,body,_=self.request('GET','/api/unknown')
        self.assertEqual(status,404)
        status,body,_=self.request('POST','/api/run',{'running':'maybe'})
        self.assertEqual(status,400)

    def test_unsupported_mobility_mode(self):
        status,body,_=self.request('POST','/api/mobility',{'mode':'spaceflight'})
        self.assertEqual(status,400)

    def test_rejected_updates_leave_state_and_profile_unchanged(self):
        initial = run.ENGINE.status()
        status, _, _ = self.request('POST', '/api/config', {'base_pps': 150, 'bogus': 1})
        self.assertEqual(status, 400)
        self.assertEqual(run.ENGINE.config, initial['config'])
        status, _, _ = self.request('POST', '/api/scenario',
                                    {'scenario': 'flood', 'attacker': 'V02'})
        self.assertEqual(status, 400)
        self.assertEqual(run.ENGINE.attacker, initial['attacker'])
        self.assertFalse(run.SETTINGS.exists())

    def test_control_endpoints_and_preview_have_no_persistence_side_effect(self):
        before=run.ENGINE.status()
        for path,key in (('/api/flows','flows'),('/api/events','events')):
            status,body,_=self.request('GET',path)
            self.assertEqual(status,200);self.assertIn(key,json.loads(body))
        status,body,_=self.request('POST','/api/policy-preview',dict(source_ip='10.0.0.7',destination_ip='10.0.0.2',protocol='UDP',src_port=40007,dst_port=9999,size=1024))
        self.assertEqual(status,200);self.assertEqual(json.loads(body)['action'],'ALLOW')
        status,body,_=self.request('POST','/api/rules-analyze',dict(source='V07',action='DROP'))
        self.assertEqual(status,200);self.assertIn('warnings',json.loads(body))
        self.assertFalse(run.SETTINGS.exists())
        self.assertEqual(run.ENGINE.status(),before)

    def test_combined_trial_flow_counters_and_timeline_over_local_http(self):
        self.request('POST','/api/scenario',dict(scenario='combined'))
        for _ in range(140):run.ENGINE.step(.1)
        status,body,_=self.request('GET','/api/state')
        snapshot=json.loads(body)
        self.assertEqual(status,200)
        rows={r['id']:r for r in snapshot['flow_table']}
        self.assertGreater(rows['m2-block:V07']['match_count'],0)
        self.assertGreater(rows['m3-meter:V07']['match_count'],0)
        self.assertEqual(snapshot['decision_inspector']['V07']['last_packet']['scope'],'actual simulated packet')
        self.assertTrue(any(e['kind']=='M3 · INVALID' and e['vehicle']=='V07' for e in snapshot['controller_events']))

    def test_advanced_rule_persists_and_reloads_with_defaults_for_legacy_rules(self):
        fields=dict(label='IPv4 match',source='V07',destination='V02',protocol='UDP',
                    source_ip='10.0.0.7',destination_ip='10.0.0.2',src_port=40007,dst_port=9999,action='METER',rate_kbps=200)
        status,body,_=self.request('POST','/api/rules',fields)
        self.assertEqual(status,200)
        saved=json.loads(run.SETTINGS.read_text())
        run.ENGINE=run.SimEngine();run.load_profile()
        rule=next(r for r in run.ENGINE.rules if r['label']=='IPv4 match')
        for name,value in fields.items():self.assertEqual(rule[name],value)
        self.assertEqual(len(saved['rules']),len(run.ENGINE.rules))
        self.assertEqual(next(r for r in run.ENGINE.rules if r['id']=='rule-example')['destination'],'*')

    def test_profile_failure_rolls_back_controller_and_preserves_saved_file(self):
        self.request('POST','/api/rules',dict(source='V07',action='DROP'))
        before=run.ENGINE.status();saved=run.SETTINGS.read_bytes()
        with patch.object(run,'save_profile',side_effect=OSError('simulated disk failure')):
            status,body,_=self.request('POST','/api/rules',dict(source='V08',action='DROP'))
        self.assertEqual(status,500);self.assertIn('rolled back',json.loads(body)['error'])
        self.assertEqual(run.ENGINE.status(),before)
        self.assertEqual(run.SETTINGS.read_bytes(),saved)

    def test_invalid_preview_and_protected_rule_fields_are_rejected(self):
        for path,data in (('/api/policy-preview',dict(source_ip='not-an-ip')),
                          ('/api/rules',dict(origin='M2',action='DROP')),
                          ('/api/rules-analyze',dict(priority=1.5))):
            status,body,_=self.request('POST',path,data)
            self.assertEqual(status,400);self.assertIn('error',json.loads(body))
        self.assertFalse(run.SETTINGS.exists())

    def test_duplicate_saved_ids_do_not_partially_apply_configuration(self):
        profile={'config':{'base_pps':300},'rules':[dict(id='duplicate',action='DROP'),dict(id='duplicate',action='ALLOW')]}
        run.SETTINGS.write_text(json.dumps(profile))
        run.load_profile()
        self.assertEqual(run.ENGINE.config['base_pps'],120)
        self.assertEqual(run.ENGINE.m2_config.base_threshold_pps,120)
        self.assertEqual(len(run.ENGINE.rules),1)

    def test_concurrent_changes_persist_one_complete_snapshot(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            responses = list(pool.map(lambda i: self.request('POST', '/api/rules', {
                'label': f'Concurrent {i}', 'source': 'V07', 'action': 'DROP',
                'traffic': 'UDP_FLOOD', 'priority': 500, 'enabled': True}), range(10)))
        self.assertTrue(all(status == 200 for status, _, _ in responses))
        profile = json.loads(run.SETTINGS.read_text(encoding='utf-8'))
        self.assertEqual(profile['rules'], run.ENGINE.status()['rules'])
        self.assertEqual(len({r['id'] for r in profile['rules']}), 11)

    def test_concurrent_edits_persist_one_whole_revision(self):
        _,body,_=self.request('POST','/api/rules',dict(source='V07',action='ALLOW'))
        rid=json.loads(body)['rules'][-1]['id']
        changes=[dict(source='V07',destination='V02',protocol='UDP',dst_port=9000+i,
                      priority=600+i,action='METER',rate_kbps=200+i) for i in range(5)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            responses=list(pool.map(lambda data:self.request('POST',f'/api/rules/{rid}',data),changes))
        self.assertTrue(all(status==200 for status,_,_ in responses))
        rule=next(r for r in run.ENGINE.rules if r['id']==rid)
        self.assertIn((rule['priority'],rule['dst_port'],rule['rate_kbps']),[(r['priority'],r['dst_port'],r['rate_kbps']) for r in changes])
        self.assertEqual(json.loads(run.SETTINGS.read_text())['rules'],run.ENGINE.rules)

    def test_worker_stops_without_advancing_after_stop(self):
        stop = threading.Event()
        stop.set()
        worker = threading.Thread(target=run.run_engine, args=(stop,))
        worker.start()
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(run.ENGINE.t, 0)

    def test_busy_port_fails_main_before_starting_worker(self):
        with patch.object(sys, 'argv', ['run.py', '--no-browser', '--port', str(self.port)]), \
             patch.object(run.threading, 'Thread') as thread, \
             redirect_stderr(io.StringIO()) as error:
            with self.assertRaises(SystemExit) as exit_error:
                run.main()
        self.assertEqual(exit_error.exception.code, 2)
        self.assertIn('Could not start local server', error.getvalue())
        thread.assert_not_called()

    def test_launcher_forwards_options_and_uses_its_directory(self):
        launcher = (run.BASE / 'START_WINDOWS.bat').read_text()
        self.assertIn('cd /d "%~dp0"', launcher)
        self.assertIn('py -3 main.py %*', launcher)
        self.assertIn('python main.py %*', launcher)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows batch launcher')
    def test_launcher_runs_help_with_an_available_python(self):
        command_processor = os.environ.get('ComSpec', r'C:\Windows\System32\cmd.exe')
        result = subprocess.run([command_processor, '/c', str(run.BASE / 'START_WINDOWS.bat'), '--help'],
                                cwd=run.BASE.parent, input='\n', text=True,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('MarsVanet unified visual simulator', result.stdout)
        self.assertIn('--port', result.stdout)


if __name__=='__main__': unittest.main()
