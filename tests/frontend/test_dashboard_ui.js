/* Node's built-in test runner checks presentation logic without a browser or network. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'scripts', 'app.js'), 'utf8');
const m2Source = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'scripts', 'm2-traffic.js'), 'utf8');
const doubtSource = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'scripts', 'doubt-verification.js'), 'utf8');
const m4Source = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'scripts', 'm4-verification.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'pages', 'index.html'), 'utf8');
const nodes = new Map();
const document = {
  addEventListener() {},
  createElement(tag){return {
    tagName:tag,children:[],textContent:'',dataset:{},attributes:{},listeners:{},
    get firstElementChild(){return this.children[0];},
    get lastElementChild(){return this.children.at(-1);},
    append(...children){this.children.push(...children);},
    replaceChildren(...children){this.children=children;},
    addEventListener(name, listener){this.listeners[name]=listener;},
    setAttribute(name, value){this.attributes[name]=value;},
    getAttribute(name){return this.attributes[name];},
  };},
  getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, {
      hidden: true, textContent: '',
      classList: {toggle() {}},style:{},
      value:'',replaceChildren(...children){this.children=[...children];},append(...children){this.children.push(...children);},
      children: Array.from({length: 5}, () => ({classList: {toggle() {}}})),
    });
    return nodes.get(id);
  },
};
const context = vm.createContext({document, console, URLSearchParams});
vm.runInContext(m2Source, context);
vm.runInContext(doubtSource, context);
vm.runInContext(m4Source, context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'scripts', 'stage5.js'), 'utf8'), context);
vm.runInContext(source, context);
const call = (expression) => vm.runInContext(expression, context);

test('Stage 5 uses selected polling, discards stale responses and renders explicit zero', () => {
  document.hidden = false;
  call('currentTab="stage5"; selectInspectionVehicle("V01"); stage5Invalidate()');
  context.stage5Fixture = {schema:'marsnet.stage5.candidate.v1', session:'fixture', generation:1, time:2, vehicle:'V01',
    settings:{enabled:true,next_run:true}, baseline:'legacy', physical_checks:true,
    confidence_now:0, candidate:{score:.75,alpha:.12,k:5,updated_at:1}};
  call('acceptStage5(stage5PollRequest(),stage5Fixture); const staleStage5 = stage5PollRequest();');
  assert.equal(nodes.get('stage5Candidate').children[2].lastElementChild.textContent,'0');
  assert.equal(nodes.get('stage5Candidate').children[3].lastElementChild.textContent,'Unavailable');
  call('selectInspectionVehicle("V02"); acceptStage5(staleStage5,stage5Fixture)');
  assert.equal(call('stage5View'),null);
  assert.match(call('stage5PollRequest().path'),/stage5_vehicle=V02/);
  document.hidden = true;
  assert.equal(call('stage5PollRequest()'),null);
  document.hidden = false;
});

function m4Fixture() {
  for (const id of ['m4Usage','m4Totals','m4Claim','m4Method','m4ClaimFields','m4AssessmentFields',
    'm4Gates','m4Witnesses','m4Groups','m4Sessions','m4History','m4Handoffs']) nodes.set(id, document.createElement('div'));
  document.hidden = false;
  call('currentTab="m4"; selectInspectionVehicle("V01"); m4Invalidate()');
  const mode = {application:true,collection:true,live:true,method:'grouped_quality_weighted'};
  const identity = '<img src=x onerror=alert(1)>';
  const sample = {id:identity,target:'1:fixture',source:'V01',episode:1,semantic_class:'factual_claim',event:'obstruction',
    scope:{road_id:'road-a',lane_id:'lane-a',bounds:[0,0,10,10]},observed:0,valid_from:0,expires:8,blocked:true,
    urgency:false,criticality:null,supersedes:null,lifecycle:'current',state:'UNEXAMINED',relays:[]};
  const session = {id:'live-1',claim_id:identity,source:'V01',target:'1:fixture',episode:1,method:mode.method,
    route:'critical_claim',priority:'critical',state:'AWAITING_RESPONSES',start:1,deadline:6,passive:1,queries:[],
    query_count:0,outstanding:0,disposition:null,reasons:[]};
  context.m4Data = {schema:'marsnet.m4.dashboard.v1',session:'test',generation:1,time:2,vehicle:'V01',episode:1,
    target:'1:fixture',token:'token-a',running:true,settings:{active:mode,next_run:mode,methods:[mode.method],
    dependencies:{observer:true,scheduler:true,next_observer:true,next_scheduler:true}},
    limits:{sessions:6,queries:12,accepted_bytes:49152,offered_bytes:58368,window:5},
    usage:{sessions:1,outstanding:0,queries:0,accepted_bytes:0,offered_bytes:0},counters:{},body:{
      sessions:[session],claims:[sample],outcomes:[],handoffs:[],assessment:{method:mode.method,time:1.5,
        disposition:'INCONCLUSIVE_CONFLICT',direction:0,diagnostics:{conflict:1,effective_groups:2,strength:1.5,
          positive_mass:.75,negative_mass:.75,leave_one_out:[-1,1],largest_weight_share:.5,full_coverage_groups:2},
        unavailable:[],reasons:[],counts:{raw:2,eligible:2,distinct_roots:2,groups:2,unknown:0,excluded:0,exclusions:[]},
        gates:[],evidence:[],groups:[]}}};
}

test('M4 renders untrusted identifiers as text and distinguishes zero from unavailable', () => {
  m4Fixture();
  call('acceptM4(m4PollRequest(), m4Data)');
  const direction = nodes.get('m4AssessmentFields').children[1].lastElementChild;
  assert.equal(direction.textContent,'0');
  const title = nodes.get('m4Sessions').children[0].children[0];
  assert.equal(title.tagName,'button');
  assert.match(title.textContent,/<img src=x onerror=/);
  assert.equal(title.children.length,0);
  assert.equal(nodes.get('m4ClaimStatus').textContent,'Delivered · unexamined');
  call('acceptM4(m4PollRequest(), {...m4Data,token:"missing",body:{...m4Data.body,assessment:{...m4Data.body.assessment,direction:null,unavailable:["ADAPTIVE_CONFIDENCE_UNAVAILABLE"]}}})');
  assert.equal(nodes.get('m4AssessmentFields').children[1].lastElementChild.textContent,'Unavailable');
  assert.match(nodes.get('m4AssessmentStatus').textContent,/ADAPTIVE_CONFIDENCE_UNAVAILABLE/);
});

test('M4 keeps DOM rows on token hits while the simulation countdown advances', () => {
  m4Fixture();
  call('acceptM4(m4PollRequest(), m4Data)');
  const row = nodes.get('m4Sessions').children[0];
  assert.match(row.lastElementChild.textContent,/4 s remaining/);
  assert.match(call('m4PollRequest().path'), /m4_token=token-a/);
  call('acceptM4(m4PollRequest(), {...m4Data,body:undefined,time:3})');
  assert.equal(nodes.get('m4Sessions').children[0],row);
  assert.match(row.lastElementChild.textContent,/3 s remaining/);
});

test('M4 rejects stale requests across selection, generation and hidden tabs', () => {
  m4Fixture();
  call('acceptM4(m4PollRequest(), m4Data); const staleM4 = m4PollRequest(); m4Invalidate("", "1:new");');
  call('acceptM4(staleM4, m4Data)');
  assert.equal(call('m4View'),null);
  assert.match(call('m4PollRequest().path'), /m4_claim=1%3Anew/);
  call('m4Invalidate(); acceptM4(m4PollRequest(),m4Data); acceptM4(m4PollRequest(),{...m4Data,generation:0})');
  assert.equal(call('m4View.generation'),1);
  call('selectInspectionVehicle("V02")');
  assert.equal(call('m4View'),null);
  assert.match(call('m4PollRequest().path'), /m4_vehicle=V02/);
  document.hidden = true;
  assert.equal(call('m4PollRequest()'),null);
  document.hidden = false;
  call('currentTab="overview"');
  assert.equal(call('m4PollRequest()'),null);
  assert.match(html,/data-tab="m4">M4 — Hybrid Verification/);
});

function doubtFixture() {
  for (const id of ['dvScores','dvFamilies','dvBudgets','dvTotals','dvPendingRows','dvCandidateEvidence',
    'dvRecentDecisions','dvPhysical','dvParameterValues']) nodes.set(id, document.createElement('div'));
  document.hidden = false;
  call("currentTab='doubt'; selectInspectionVehicle('V07'); dvInvalidate()");
  const flags = {observer:true,scheduler:true};
  const candidate = {
    candidate_id:1, kind:'vehicle_advisory', vehicle_id:'V07', claim_id:null, claim_scope:null,
    run_id:1, presence_episode:7, observed_at:3, evaluated_at:3, created_at:3, expires_at:8,
    priority_basis:'m3', behavioral_doubt:.8, evidence_gap:.5, lane:'behavioral',
    route:'elevated_doubt', reason_codes:['PERSISTENT_ELEVATED_DOUBT'], audit_interval_index:null,
    evidence_refs:[{family:'m3', identity:'3/3', observed_from:3, observed_at:3, expires_at:8, reported_at:3}],
  };
  context.dvFixture = {
    schema:'marsnet.doubt_verification.dashboard.v1', session:'test', generation:1,
    time:5, running:true, active:true, vehicle:'V07', presence_episode:7, evaluated_at:5,
    settings:{active:flags,next_run:flags}, parameters:{pending_capacity:24,budget_interval:5,
      dispatch_budget:4,dispatch_per_vehicle:1,audit_budget:1,elevated_threshold:.70},
    prerequisites:{m2:{collection:false,preprocessing:false,evidence:false},m3:true},
    budget:{interval_index:1,global_used:1,vehicle_used:0,audits_used:0},
    doubt_token:'doubt-v07', queue_token:'queue-1',
    doubt:{schema:'marsnet.behavioral_doubt.v1',vehicle:'V07',episode:7,rsu:'RSU-2',region:'east',
      behavioral_doubt:0,evidence_gap:.5,diagnostic_mean:0,sensitivity_interval:[0,.5],
      m2:{score:null,reason_codes:['INSUFFICIENT_BASELINE']},m3:{score:0,reason_codes:['COMPARABLE_PHYSICAL_CHECKS']},
      traffic:null,physical:[],physical_count:0,physical_diagnostic:null},
    queue:{schema:'marsnet.verification_scheduler.v1',pending_count:2,lanes:{critical:1,behavioral:1},
      pending:[{...candidate,candidate_id:2,kind:'claim_request',claim_id:'fixture',vehicle_id:'V01',
        lane:'critical',route:'critical_claim',behavioral_doubt:null},candidate],
      totals:{admitted:3,dispatched:1},recent:[]},
  };
}

test('Doubt displays measured zero separately from missing mean and evidence support', () => {
  doubtFixture();
  call('acceptDoubtDashboard(dvPollRequest(), dvFixture)');
  const values = id => nodes.get(id).children.map(row => row.lastElementChild.textContent);
  assert.deepEqual(values('dvScores'), ['0','0.5','0','[0, 0.5]']);
  assert.match(nodes.get('dvDoubtStatus').textContent,/partial/);
  assert.match(values('dvFamilies')[0],/Insufficient reference support/);
  call("acceptDoubtDashboard(dvPollRequest(), {...dvFixture,time:6,doubt_token:'stale',doubt:{...dvFixture.doubt,behavioral_doubt:null,diagnostic_mean:null,evidence_gap:1,sensitivity_interval:[0,1],m3:{score:null,reason_codes:['STALE_PHYSICAL_OBSERVATIONS']}}})");
  assert.deepEqual(values('dvScores'), ['Unavailable','1','Unavailable','[0, 1]']);
  assert.match(values('dvFamilies')[1],/Stale evidence/);
});

test('Scheduler shows distinct candidate types, remaining queue and interval versus cumulative counts', () => {
  doubtFixture();
  call('acceptDoubtDashboard(dvPollRequest(), dvFixture)');
  const rows = nodes.get('dvPendingRows').children;
  assert.equal(rows[0].children[0].lastElementChild.textContent, 'fixture');
  assert.equal(rows[1].children[0].children.length, 1);
  assert.match(rows[1].children[0].firstElementChild.textContent,/Vehicle advisory/);
  assert.equal(rows[0].children[1].firstElementChild.textContent,'Critical');
  assert.equal(rows[0].children[2].textContent,'Unavailable');
  assert.match(nodes.get('dvQueueStatus').textContent,/2 of 24 pending/);
  assert.equal(nodes.get('dvBudgets').children[0].lastElementChild.textContent, '1 / 4');
  assert.equal(nodes.get('dvTotals').children[0].lastElementChild.textContent, '3');
  rows[1].children[0].firstElementChild.listeners.click();
  assert.match(nodes.get('dvCandidateEvidence').children[0].textContent,/M3 3\/3/);
  call("acceptDoubtDashboard(dvPollRequest(), {...dvFixture,time:5.1,doubt:undefined,queue:undefined})");
  assert.equal(nodes.get('dvPendingRows').children, rows);
  assert.match(call('dvPollRequest().path'), /dv_doubt=doubt-v07.*dv_queue=queue-1/);
  call("acceptDoubtDashboard(dvPollRequest(), {...dvFixture,time:8,queue_token:'empty',queue:{...dvFixture.queue,pending_count:0,pending:[],lanes:{},recent:[{candidate_id:1,outcome:'expired',reason:'CANDIDATE_EXPIRED'}]}})");
  assert.equal(nodes.get('dvCandidateInspector').hidden,true);
  assert.match(nodes.get('dvCandidateStatus').textContent,/expired/);
  assert.match(nodes.get('dvPendingStatus').textContent,/No candidates/);
});

test('Doubt rejects stale requests across shared selection, run resets and presence episodes', () => {
  doubtFixture();
  call('globalThis.previousDoubtRequest=dvPollRequest(); acceptDoubtDashboard(previousDoubtRequest,dvFixture)');
  call("selectInspectionVehicle('V01'); dvInvalidate(); acceptDoubtDashboard(previousDoubtRequest,dvFixture)");
  assert.equal(nodes.get('dvDoubtData').hidden,true);
  assert.match(call('dvPollRequest().path'),/dv_vehicle=V01/);
  assert.match(call("currentTab='m2'; m2Invalidate(); m2PollRequest().path"),/m2_vehicle=V01/);
  call("currentTab='doubt'; selectInspectionVehicle('V07'); dvInvalidate(); acceptDoubtDashboard(dvPollRequest(),dvFixture)");
  call("acceptDoubtDashboard(dvPollRequest(), {...dvFixture,time:5.5,active:false,presence_episode:undefined,doubt_token:null,doubt:undefined})");
  assert.match(nodes.get('dvDoubtStatus').textContent,/inactive/);
  call("acceptDoubtDashboard(dvPollRequest(), {...dvFixture,time:6,presence_episode:12,doubt:undefined})");
  assert.equal(nodes.get('dvDoubtData').hidden,true);
  call("acceptDoubtDashboard(dvPollRequest(), {...dvFixture,time:0,generation:2,doubt_token:null,doubt:undefined}); acceptDoubtDashboard(dvPollRequest(),dvFixture)");
  assert.equal(nodes.get('dvDoubtData').hidden,true);
  assert.match(html,/id="openDoubtInspector"/);
});

test('Doubt settings and hidden views do not start extra state requests', () => {
  doubtFixture();
  call("acceptDoubtDashboard(dvPollRequest(),dvFixture); $('dvObserverSetting').checked=false; syncDoubtSettings()");
  assert.equal(nodes.get('dvSchedulerSetting').disabled,true);
  assert.equal(nodes.get('dvSchedulerSetting').checked,false);
  document.hidden = true;
  assert.equal(call('dvPollRequest()'),null);
  document.hidden = false;
  assert.equal(call("runMutationCount=1; dvPollRequest()"),null);
  call("runMutationCount=0; currentTab='overview'; dvInvalidate()");
  assert.equal(call('dvPollRequest()'),null);
});

function m2Fixture() {
  for (const id of ['m2RawMetrics','m2FeatureMetrics','m2ReferenceMetrics','m2Feature','m2Window','m2Direction']) {
    const node = document.createElement('div');
    node.replaceChildren = (...children) => { node.children = children; };
    Object.defineProperty(node, 'options', {get: () => node.children});
    nodes.set(id, node);
  }
  nodes.get('m2Window').value = 'short';
  nodes.get('m2Direction').value = 'outgoing';
  document.hidden = false;
  call("currentTab='m2'; selectedVehicle='V07'; m2Invalidate()");
  const flags = {collection:true, preprocessing:true, evidence:true};
  context.m2Fixture = {
    schema:'marsnet.m2.dashboard.v1', session:'test', generation:0, time:20, vehicle:'V07', active:true,
    settings:{active:flags, next_run:flags}, m2_state:'NORMAL', context:{rsu:'RSU-2',region:'east'},
    raw_token:'raw-v07', sample_token:'sample-v07', sample_status:'available', sample_age_seconds:0,
    raw:{time:20, windows:{short:{window_seconds:1,observed_seconds:1,quality:'complete',
      outgoing:{packets:0,packets_per_second:0,bytes_per_second:0,mean_interarrival_seconds:null}}}},
    sample:{vehicle:'V07', window:'medium', window_start:15, window_end:20, window_seconds:5,
      evidence_schema:'marsnet.m2.evidence.v1', feature_schema:'marsnet.m2.preprocessing.v1', m2_state:'NORMAL',
      key:['global',5], reason_codes:['GLOBAL_BASELINE_FALLBACK'], heuristic_codes:['ELEVATED_PACKET_RATE'],
      quality:{observation:'complete',observed_seconds:5,coverage:1,valid:true,context_stable:true},
      baseline:{scope:'global',version:'runtime-v1',key:['global',5],sample_count:6,distinct_vehicles:3,
        age_seconds:5,updated_at:15,context_coverage:2},
      features:[{name:'outgoing_pps',raw:0,unit:'packets/s',scale:'log1p',preprocessed:0,
        standardized:null,deviation:0,baseline_sample_sufficient:true}],
      reference_statistics:{outgoing_pps:{count:6,vehicles:3,mean:0,median:0,std:0,mad:0}}},
  };
}

test('M2 renders zero, missing observations, baseline fallback and separate code lists', () => {
  m2Fixture();
  call("acceptM2(m2PollRequest(), m2Fixture)");
  assert.equal(document.getElementById('m2PacketRate').textContent, '0 packets/s');
  assert.equal(nodes.get('m2RawMetrics').children[4].lastElementChild.textContent, 'Insufficient observations');
  assert.equal(nodes.get('m2FeatureMetrics').children[2].lastElementChild.textContent, 'Unavailable');
  assert.equal(nodes.get('m2FeatureMetrics').children[3].lastElementChild.textContent, '0');
  assert.match(document.getElementById('m2Baseline').textContent,/global reference \(fallback\).*age 5 s/);
  assert.match(document.getElementById('m2QualityCodes').textContent,/GLOBAL_BASELINE_FALLBACK/);
  assert.match(document.getElementById('m2HeuristicCodes').textContent,/ELEVATED_PACKET_RATE/);
  assert.match(document.getElementById('m2ReferenceKey').textContent,/runtime-v1.*updated at T\+15 s/);
  assert.equal(nodes.get('m2ReferenceMetrics').children.length, 0);
  call("$('m2ReferenceDetails').open=true; renderM2()");
  assert.equal(nodes.get('m2ReferenceMetrics').children[2].lastElementChild.textContent, '0');
  call("$('m2ReferenceDetails').open=false");
  const rows = nodes.get('m2RawMetrics').children.slice();
  const options = nodes.get('m2Feature').options;
  call("acceptM2(m2PollRequest(), {...m2Fixture, raw:undefined, sample:undefined})");
  assert.equal(nodes.get('m2RawMetrics').children[0], rows[0]);
  assert.equal(nodes.get('m2Feature').options, options);
  assert.match(call("m2PollRequest().path"), /m2_raw=raw-v07.*m2_sample=sample-v07/);
});

test('M2 ignores prior selection and run responses and clears empty or failed snapshots', () => {
  m2Fixture();
  call("globalThis.oldM2Request=m2PollRequest(); acceptM2(oldM2Request,m2Fixture)");
  call("selectedVehicle='V01'; m2Invalidate(); acceptM2(oldM2Request,m2Fixture)");
  assert.equal(document.getElementById('m2SampleData').hidden, true);
  call("selectedVehicle='V07'; m2Invalidate(); acceptM2(oldM2Request,m2Fixture)");
  assert.equal(document.getElementById('m2RawData').hidden, true);
  call("acceptM2(m2PollRequest(), {...m2Fixture,time:0,generation:1,sample_token:null,sample_status:'awaiting_observation'})");
  call("acceptM2(m2PollRequest(),m2Fixture)");
  assert.equal(document.getElementById('m2SampleData').hidden, true);
  assert.match(document.getElementById('m2SampleStatus').textContent,/first eligible/);
  call("acceptM2(m2PollRequest(), {...m2Fixture,generation:1,time:7,sample_token:null,sample_status:'stale_evidence'})");
  assert.match(document.getElementById('m2SampleStatus').textContent,/stale/);
  call("acceptM2(m2PollRequest(), {...m2Fixture,generation:1,time:5})");
  assert.match(document.getElementById('m2SampleStatus').textContent,/stale/);
  call("acceptM2(m2PollRequest(), {...m2Fixture,generation:1,time:8,sample:{...m2Fixture.sample,features:[null]}})");
  assert.match(document.getElementById('m2SampleStatus').textContent,/evidence unavailable/);
  call("acceptM2(m2PollRequest(), null)");
  assert.match(document.getElementById('m2SampleStatus').textContent,/snapshot unavailable/);
  call("m2Invalidate('Connection unavailable. Retrying traffic observations.')");
  assert.equal(document.getElementById('m2RawData').hidden, true);
  assert.match(document.getElementById('m2SampleStatus').textContent,/Connection unavailable/);
});

test('M2 piggybacks on the visible state poll and disables dependent settings', () => {
  m2Fixture();
  call("acceptM2(m2PollRequest(),m2Fixture); $('m2CollectionSetting').checked=false; syncM2Options()");
  assert.equal(document.getElementById('m2PreprocessingSetting').checked, false);
  assert.equal(document.getElementById('m2EvidenceSetting').disabled, true);
  assert.equal(document.getElementById('m2SaveSettings').disabled, false);
  document.hidden = true;
  assert.equal(call("m2PollRequest()"), null);
  document.hidden = false;
  assert.equal(call("currentTab='policies'; m2PollRequest()"), null);
  assert.equal(call("currentTab='m2'; runMutationCount=1; m2PollRequest()"), null);
  call("currentTab='overview'; runMutationCount=0; m2Invalidate()");
});

test('adaptive inspector distinguishes the current region and last evidence region', () => {
  context.trustFixture = {
    zone:'east', alpha:.20, beta:.03, k:6, prior:.80, initial_prior:.70,
    confidence:.1, classification:'PROVISIONAL', source:'Synthetic: test',
    profile_version:2, model_version:'test-1',
    latest:{explanation:'Invalid observation', reason:'Displacement', delta:-.16,
      zone:'west', profile_version:1},
  };
  const {profile, decision} = call('adaptiveTrustText(trustFixture)');
  assert.match(profile,/Region east.*IWF 0\.2.*K 6.*initial prior 0\.70.*PROVISIONAL.*Synthetic/);
  assert.match(decision,/Invalid observation.*-0\.160.*west v1/);
  assert.match(html, /id="trustForm"/);
});

test('only the visible event panel builds nodes and unchanged events retain their DOM', () => {
  const events=Array.from({length:180},(_,i)=>({id:180-i,time:i,kind:'M2',message:`event ${i}`,level:'info'}));
  context.eventFixture={events:events.slice(0,65),controller_events:events};
  call("state=eventFixture;currentTab='overview';eventRenderKeys.clear();renderEvents()");
  assert.equal(nodes.get('eventList').children.length,5);
  const first=nodes.get('eventList').children[0];
  call('renderEvents()');
  assert.equal(nodes.get('eventList').children[0],first);
  call("currentTab='policies';renderEvents()");
  assert.equal(nodes.get('controlEventList').children.length,180);
  call("state=null;currentTab='overview';eventRenderKeys.clear()");
});

test('chart redraws only when dirty and hidden documents do not render', () => {
  const local=vm.createContext({document:{hidden:false,addEventListener(){}},console,requestAnimationFrame(){}});
  vm.runInContext(source,local);
  vm.runInContext("let mapCalls=0,chartCalls=0;drawMap=()=>mapCalls++;drawTraffic=()=>chartCalls++;for(let t=40;t<=5000;t+=40){if(t%1000===0)trafficDirty=true;frame(t)}",local);
  assert.equal(vm.runInContext('mapCalls',local),125);
  assert.equal(vm.runInContext('chartCalls',local),6);
  vm.runInContext('document.hidden=true;frame(5100)',local);
  assert.equal(vm.runInContext('mapCalls',local),125);
});

test('sidebar controls use natural height and desktop width is available', () => {
  const css=fs.readFileSync(path.join(__dirname,'..', '..', 'frontend', 'styles', 'styles.css'),'utf8');
  assert.match(css,/\.scenario-panel,\.inspector-panel\{flex:0 0 auto;height:auto;overflow:visible\}/);
  assert.match(css,/main\{max-width:none;/);
  assert.match(css,/\.toolbar\{flex-wrap:wrap;/);
});

test('packet colors and endpoints distinguish forwarding, rate limits, and drops', () => {
  assert.equal(call("packetVisual({ok:true,traffic:'SAFETY',reason:'FORWARDED'}).label"), 'Safety delivered');
  assert.equal(call("packetVisual({ok:true,traffic:'UDP_FLOOD',reason:'FORWARDED'}).label"), 'Flood delivered');
  assert.equal(call("packetVisual({ok:false,traffic:'UDP_FLOOD',reason:'RATE_LIMIT'}).label"), 'Rate-limited');
  assert.equal(call("packetVisual({ok:false,traffic:'UDP_FLOOD',reason:'M2_TEMP_BLOCK'}).label"), 'Dropped');
  assert.equal(call("packetVisual({ok:false,traffic:'UDP_FLOOD',reason:'RATE_LIMIT'}).stop"), .58);
});

test('guided sequence waits for observed stages and a timed recovery', () => {
  const snapshot = {time: 5, vehicles:[{id:'V07',m2_state:'NORMAL'}]};
  context.snapshot = snapshot;
  assert.equal(call("demoTransition('baseline',snapshot,0,'V07')"), 'flood');
  assert.equal(call("demoTransition('flood',snapshot,5,'V07')"), 'flood');
  snapshot.vehicles[0].m2_state = 'METER';
  assert.equal(call("demoTransition('flood',snapshot,5,'V07')"), 'detected');
  snapshot.time = 15; snapshot.vehicles[0].m2_state = 'BLOCK';
  assert.equal(call("demoTransition('detected',snapshot,5,'V07')"), 'mitigated');
  snapshot.time = 18;
  assert.equal(call("demoTransition('mitigated',snapshot,15,'V07')"), 'recovering');
  assert.equal(call("demoTransition('recovering',snapshot,18,'V07')"), 'recovering');
  snapshot.time = 48; snapshot.vehicles[0].m2_state = 'NORMAL';
  assert.equal(call("demoTransition('recovering',snapshot,18,'V07')"), 'complete');
});

test('demo surfaces an unobserved mitigation instead of claiming success', () => {
  context.snapshot = {time: 50, vehicles:[{id:'V07',m2_state:'NORMAL'}]};
  assert.equal(call("demoTransition('flood',snapshot,5,'V07')"), 'stalled');
});

test('handover cue appears only for a recent completed handover', () => {
  context.snapshot = {time: 12, events:[{kind:'HANDOVER',time:11,message:'V07: RSU-1 → RSU-2'}]};
  call('rememberHandovers(snapshot)');
  assert.equal(nodes.get('handoverBanner').hidden, false);
  assert.match(nodes.get('handoverBanner').textContent, /V07: RSU-1 → RSU-2/);
  context.snapshot = {time: 17, events:[]};
  call('rememberHandovers(snapshot)');
  assert.equal(nodes.get('handoverBanner').hidden, true);
});

test('vehicle interpolation is time bounded and follows a right-angle road turn', () => {
  const segment = call('({from:{x:0,y:0,angle:0},to:{x:10,y:10,angle:90},at:100,duration:400,corner:routeCorner({x:0,y:0,angle:0},{x:10,y:10,angle:90})})');
  context.segment = segment;
  assert.equal(call('interpolateVehicle(segment,100).x'), 0);
  assert.equal(call('interpolateVehicle(segment,300).x'), 10);
  assert.equal(call('interpolateVehicle(segment,300).y'), 0);
  assert.equal(call('interpolateVehicle(segment,700).y'), 10);
  assert.equal(call('interpolateVehicle(segment,150,true).y'), 10);
  assert.equal(call('motionDuration(.45,1,true,false)'), 450);
  assert.equal(call('motionDuration(3,1,true,false)'), 650);
  assert.equal(call('motionDuration(.45,1,false,false)'), 0);
  assert.equal(call('motionDuration(.45,1,true,true)'), 0);
  assert.equal(call('motionDuration(0,1,true,false)'), 0);
});

test('map display defaults avoid clutter and every layer has a control', () => {
  assert.equal(call('mapDisplay.associations'), false);
  assert.equal(call('mapDisplay.labels'), false);
  for (const key of ['coverage','associations','packets','labels','attacks','lowEffects']) {
    assert.match(html, new RegExp(`data-map-display="${key}"`));
  }
  call('setMapDisplay("coverage",false);setMapDisplay("packets",false);setMapDisplay("unknown",true)');
  assert.equal(call('mapDisplay.associations'), false);
  assert.equal(call('mapDisplay.packets'), false);
  assert.equal(call('Object.hasOwn(mapDisplay,"unknown")'), false);
});

test('reset cleanup drops old animation and handover state', () => {
  call('animatedCars.set("V01",{x:1});motion.set("V01",{});seenHandovers.add("old");handoverFx={vehicle:"V01"};clearAnimationState()');
  assert.equal(call('animatedCars.size + motion.size + seenHandovers.size'), 0);
  assert.equal(call('handoverFx'), null);
  assert.match(source, /if \(state && newState\.time < state\.time - \.1\) \{\s*clearAnimationState\(\)/);
  assert.match(source, /if \(count >= \(quiet \? 5 : 14\)\) break/);
  assert.match(source, /!mapDisplay\.associations && \(!vehicleInspected \|\| v\.id !== selectedVehicle\)/);
  assert.match(source, /mapDisplay\.lowEffects \|\| reducedMotion\?\.matches \? 100 : 33/);
});

test('authoritative motion trace keeps turns and handovers on the sampled path', () => {
  context.trace=[{time:0,x:0,y:0,angle:0,rsu:'RSU-1'},
    {time:1,x:10,y:0,angle:0,rsu:'RSU-1'},
    {time:2,x:10,y:10,angle:90,rsu:'RSU-2'}];
  assert.equal(call('sampleTrace(trace,.5).y'),0);
  assert.equal(call('sampleTrace(trace,1.5).x'),10);
  assert.equal(call('sampleTrace(trace,1.5).rsu'),'RSU-1');
  assert.equal(call('sampleTrace(trace,2).rsu'),'RSU-2');
  assert.equal(call('sampleTrace(trace,20).y'),10);
  context.segment=call('({from:{time:0},to:{time:2},at:0,duration:1000,trace})');
  assert.equal(call('interpolateVehicle(segment,250).y'),0);
  assert.equal(call('interpolateVehicle(segment,100,true).y'),10);
});

test('zoom preserves cursor position, inverse hit testing and bounded reset', () => {
  call('Object.assign(mapView,{zoom:1,x:0,y:0});zoomMap(2,200,100)');
  context.bounds={left:0,top:0,width:1100,height:660};
  assert.equal(call('mapPoint(200,100,bounds).x'),200);
  assert.equal(call('mapPoint(200,100,bounds).y'),100);
  call('zoomMap(100);mapView.x=900;clampView()');
  assert.equal(call('mapView.zoom'),3);
  assert.equal(call('mapView.x'),0);
  call('zoomMap(.01)');
  assert.equal(call('mapView.zoom'),1);
  assert.equal(call('mapView.x'),0);
  for(const id of ['zoomInBtn','zoomOutBtn','resetViewBtn','mobilityBadge'])assert.match(html,new RegExp(`id="${id}"`));
});

test('RSU inspection presents associations and honest modeled path counters', () => {
  context.inspection={rsus:[{id:'RSU-1',associated_vehicles:['V01','V02'],traffic:{path_attempts:12,path_delivered:10,path_dropped:2,delivered_bytes:4200}}],config:{rsu_range:330}};
  call('state=inspection;selectedRsu="RSU-1";updateInspector()');
  assert.equal(nodes.get('vehicleInspector').hidden,true);
  assert.equal(nodes.get('rsuInspector').hidden,false);
  assert.match(nodes.get('rsuVehicles').textContent,/V01, V02/);
  assert.match(nodes.get('rsuTraffic').textContent,/12 path attempts/);
  call('selectedRsu=null');
});

test('flood visualization is bounded while actual packet totals remain untouched', () => {
  let dots=0;
  context.fakeCtx=new Proxy({}, {get(target,key){if(key==='arc')return ()=>dots++;return ()=>{};},set(){return true;}});
  context.effects={time:1,running:false,speed_factor:1,stats:{sent:800},pulses:Array.from({length:80},(_,i)=>({t:1,traffic:'UDP_FLOOD',ok:true,route:[{x:0,y:0},{x:50,y:0}]}))};
  call('state=effects;mapDisplay.packets=true;mapDisplay.lowEffects=false;drawPackets(fakeCtx,0)');
  assert.equal(dots,5);
  assert.equal(context.effects.stats.sent,800);
  dots=0;
  call('mapDisplay.lowEffects=true;drawPackets(fakeCtx,0)');
  assert.equal(dots,2);
  assert.equal(call('packetVisual({ok:true,traffic:"BEACON"}).label'),'RSU beacon');
});

test('a rendered disconnect never borrows the newest snapshot association', () => {
  let strokes=0;
  context.linkCtx=new Proxy({}, {get(target,key){return key==='stroke'?()=>strokes++:()=>{};},set(){return true;}});
  call('state={vehicles:[{id:"V01",rsu:"RSU-2"}],rsus:[{id:"RSU-2",x:10,y:10}]};selectedVehicle="V01";vehicleInspected=true;mapDisplay.associations=false;animatedCars.set("V01",{x:0,y:0,rsu:null});drawAssociations(linkCtx)');
  assert.equal(strokes,0);
  call('animatedCars.get("V01").rsu="RSU-2";drawAssociations(linkCtx)');
  assert.equal(strokes,1);
});

test('control center distinguishes previews from actual outcomes and filters flow metadata', () => {
  context.preview={action:'METER',meter_rate_kbps:100,deciding_rule:'m3-meter:V07',reason:'Independent budgets',matching_rules:['rule-1']};
  assert.match(call('previewSummary(preview)'),/PREVIEW: METER/);
  assert.match(call('previewSummary(preview)'),/No packet was observed/);
  assert.match(call('actualDecisionSummary(null)'),/No packet/);
  context.actual={sequence:3,time:1,packet:{traffic:'UDP_FLOOD',destination:'V02'},policy_action:'METER',deciding_rule:'m3-meter:V07',outcome:'RATE_LIMIT',matched_rules:['m3-meter:V07']};
  assert.match(call('actualDecisionSummary(actual)'),/ACTUAL #3/);
  assert.match(call('actualDecisionSummary(actual)'),/RATE_LIMIT/);
  context.flows=[{id:'rule-1',source_ip:'10.0.0.7',origin:'User',active:false},{id:'m2-meter:V07',origin:'M2',active:true}];
  assert.equal(call('filterFlows(flows,{origin:"M2",status:"active"}).length'),1);
  assert.equal(call('filterFlows(flows,{query:"10.0.0.7",status:"inactive"})[0].id'),'rule-1');
  assert.equal(context.flows.length,2);
});

test('clearing a filtered timeline changes only its browser watermark', () => {
  context.events=[{id:2,origin:'M2',vehicle:'V07',kind:'RATE',message:'threshold crossing'},
    {id:1,origin:'M3',vehicle:'V08',kind:'SCORE',message:'trust recovery'}];
  const before=JSON.stringify(context.events);
  call('state={controller_events:events};clearTimelineView()');
  assert.equal(call('filterControllerEvents(events,{afterId:timelineAfterId}).length'),0);
  assert.equal(JSON.stringify(context.events),before);
  assert.equal(call('filterControllerEvents(events,{origin:"M3",vehicle:"V08",query:"recovery"}).length'),1);
  context.events.unshift({id:3,origin:'M1',kind:'RULE',message:'installed'});
  assert.equal(call('filterControllerEvents(events,{afterId:timelineAfterId})[0].id'),3);
});

test('preview HTTP helper does not feed a policy result into the snapshot renderer', async () => {
  let updates=0;
  context.fetch=async()=>({ok:true,json:async()=>({action:'ALLOW',scope:'preview'})});
  const original=call('updateState');
  context.updateProbe=()=>updates++;
  call('updateState=updateProbe');
  try{
    const result=await call('requestJSON("/api/policy-preview",{})');
    assert.equal(result.action,'ALLOW');assert.equal(updates,0);
    await call('post("/api/run",{})');assert.equal(updates,1);
  }finally{context.originalUpdate=original;call('updateState=originalUpdate');}
});

test('flow table renders actual zero and missing timestamps without fabricated matches', () => {
  call('state={flow_table:[{id:"rule-1",origin:"User",priority:800,source:"V07",source_ip:"10.0.0.7",destination:"V02",destination_ip:"10.0.0.2",protocol:"UDP",src_port:40007,dst_port:9999,traffic:"UDP_FLOOD",rsu:"*",action:"DROP",rate_kbps:null,match_count:0,last_matched:null,active:false,temporary:false}],rule_warnings:[]};renderControlCenter()');
  const table=nodes.get('flowTable').children[0];
  const cells=table.children[1].children[0].children;
  assert.equal(cells[0].textContent,'rule-1');
  assert.equal(cells[9].textContent,'0');
  assert.equal(cells[10].textContent,'—');
  assert.equal(cells[11].textContent,'INACTIVE');
  for(const id of ['ruleDestination','ruleFeedback','policyPreviewForm','eventOrigin','clearTimelineBtn','nodeDecisionPreview','nodeLastDecision'])assert.match(html,new RegExp(`id="${id}"`));
});
