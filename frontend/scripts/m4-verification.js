/* Observational M4 projection carried by the existing serial poll. */
'use strict';

const m4Options = {application: 'm4Application', collection: 'm4Collection', live: 'm4Live'};
const m4Methods = {unweighted: 'A · Unweighted', reputation_weighted: 'B · Reputation-weighted',
  grouped_quality_weighted: 'C · Grouped quality-weighted'};
const m4States = {
  UNEXAMINED: 'Delivered · unexamined', QUEUED: 'Selected · queued', CREATED: 'Session created',
  PASSIVE_EVALUATION: 'Passive evaluation', ACTIVE_COLLECTION: 'Active collection',
  AWAITING_RESPONSES: 'Awaiting responses', REASSESSMENT: 'Reassessment', CORROBORATED: 'Corroborated',
  CONTRADICTED: 'Contradicted', INCONCLUSIVE_INSUFFICIENT: 'Inconclusive · insufficient evidence',
  INCONCLUSIVE_CONFLICT: 'Inconclusive · conflicting evidence', INCONCLUSIVE_UNSTABLE: 'Inconclusive · unstable evidence',
  NON_ASSESSABLE: 'Assessment unavailable', EXPIRED: 'Expired', CANCELLED: 'Cancelled',
};
let m4View = null;
let m4Target = null;
let m4Epoch = 0;
let m4Error = '';
let m4RenderedToken;
let m4SettingsKey;
let m4Saving = false;
let m4Catalogue = null;
let m4Loading = false;
const m4Rows = new Map();
const m4Clocks = [];

function m4Visible() { return currentTab === 'm4' && !document.hidden; }

function m4Invalidate(message = '', target = null) {
  m4Epoch++;
  m4View = null;
  m4Target = target;
  m4Error = message;
  m4RenderedToken = undefined;
  m4SettingsKey = undefined;
  if (m4Visible()) renderM4Panel();
}

function m4PollRequest() {
  if (!m4Visible() || runMutationCount) return null;
  const params = new URLSearchParams({m4_vehicle: selectedVehicle});
  if (m4Target !== null) params.set('m4_claim', m4Target);
  if (m4View?.body) params.set('m4_token', m4View.token);
  return {path: `/api/state?${params}`, projection: 'm4', epoch: m4Epoch, vehicle: selectedVehicle, target: m4Target};
}

function m4Current(request) {
  return m4Visible() && !runMutationCount && request?.projection === 'm4' && request.epoch === m4Epoch
    && request.vehicle === selectedVehicle && request.target === m4Target;
}

function acceptM4(request, value) {
  if (!m4Current(request)) return;
  if (value?.schema !== 'marsnet.m4.dashboard.v1' || value.vehicle !== request.vehicle
      || (request.target !== null && request.target !== value.target) || !value.settings?.active
      || !value.settings?.next_run || !value.settings?.dependencies || !value.limits || !value.usage
      || typeof value.token !== 'string' || typeof value.session !== 'string'
      || !Number.isFinite(value.time) || !Number.isInteger(value.generation)) {
    m4Invalidate('M4 snapshot unavailable.');
    return;
  }
  const previous = m4View;
  const sameServer = previous?.session === value.session;
  if (sameServer && (value.generation < previous.generation
      || (value.generation === previous.generation && value.time < previous.time))) return;
  const sameRun = sameServer && previous.generation === value.generation;
  if (previous && m4Target !== null && (!sameRun || previous.episode !== value.episode)) {
    m4Invalidate();
    return;
  }
  const cached = sameRun && previous.token === value.token && previous.target === value.target ? previous.body : null;
  const body = value.body ?? cached;
  if (!body || !['sessions', 'claims', 'outcomes', 'handoffs'].every(key => Array.isArray(body[key]))) {
    m4Invalidate('M4 details unavailable.');
    return;
  }
  m4View = {...value, body};
  m4Error = '';
  renderM4Panel();
}

const m4Label = value => m4States[value] || value || 'Unavailable';
const m4MethodLabel = value => m4Methods[value] || 'Unavailable';
const m4Clock = value => Number.isFinite(value) ? `T+${m2Value(value, 's')}` : 'Unavailable';
const m4Number = (value, unit = '') => m2Value(value, unit, 'Unavailable');
const m4Codes = value => value?.length ? value.join(' · ') : 'None reported';
const m4Route = value => dvRoutes[value] || value || 'Unavailable';
const m4Scope = scope => scope ? `${scope.road_id} / ${scope.lane_id} [${scope.bounds.join(', ')}]` : 'Unavailable';
const m4Receipt = receipt => receipt ? `${receipt.sender_id} / episode ${receipt.sender_episode} via ${receipt.ingress_rsu}, ${m4Clock(receipt.received_at)}` : 'Unavailable';

function m4SelectOptions(id, items, selected) {
  const node = $(id);
  const identity = JSON.stringify(items);
  if (node.dataset.m4Options !== identity) {
    node.dataset.m4Options = identity;
    node.replaceChildren(...items.map(([value, label]) => {
      const opt = el('option', '', label);
      opt.value = value;
      return opt;
    }));
  }
  if (selected !== undefined) node.value = selected ?? '';
}

function m4ReadSettings() {
  return {...Object.fromEntries(Object.entries(m4Options).map(([key, id]) => [key, $(id).checked])),
    method: $('m4Method').value};
}

function syncM4Settings() {
  const settings = m4View?.settings;
  const next = settings?.next_run;
  const locked = !next || m4Saving;
  if (!locked) {
    if (!$('m4Application').checked) $('m4Collection').checked = false;
    if (!$('m4Collection').checked) $('m4Live').checked = false;
  }
  $('m4Application').disabled = locked;
  $('m4Collection').disabled = locked || !$('m4Application').checked;
  $('m4Live').disabled = locked || !$('m4Collection').checked || !settings?.dependencies.next_observer
    || !settings?.dependencies.next_scheduler;
  $('m4Method').disabled = locked || !$('m4Live').checked;
  $('m4Save').disabled = locked || Object.entries(m4ReadSettings()).every(([key, value]) => next[key] === value);
  $('m4Start').disabled = locked || !m4Catalogue || !next.live;
}

function renderM4Settings() {
  const settings = m4View?.settings;
  if (!settings) {
    m2Text('m4Dependencies', '');
    m2Text('m4SettingsState', '');
    syncM4Settings();
    return;
  }
  const {active, next_run: next, dependencies: d} = settings;
  const key = JSON.stringify(next);
  if (!m4Saving && m4SettingsKey !== key) {
    m4SettingsKey = key;
    for (const [name, id] of Object.entries(m4Options)) $(id).checked = next[name];
    m4SelectOptions('m4Method', (settings.methods || []).map(method => [method, m4MethodLabel(method)]), next.method);
  }
  const on = flag => flag ? 'on' : 'off';
  m2Text('m4Dependencies', `Stage 3 observer ${on(d.observer)} · scheduler ${on(d.scheduler)} · M2 evidence ${on(d.traffic_evidence)}. Next run Stage 3 observer ${on(d.next_observer)}, scheduler ${on(d.next_scheduler)}.`);
  m2Text('m4SettingsState', Object.keys(next).some(name => next[name] !== active[name]) ? '· changes pending' : '');
  syncM4Settings();
}

function m4OpenClaim(source, target) {
  selectInspectionVehicle(source);
  $('m4Vehicle').value = source;
  m4Invalidate('Loading selected claim.', target);
}

function m4ListRows(id, items, identify, fill) {
  const byKey = m4Rows.get(id) || new Map();
  const next = new Map();
  const rows = items.map((item, index) => {
    const key = identify(item, index);
    const row = byKey.get(key) || el('article', 'm4-entry');
    next.set(key, row);
    fill(row, item, index);
    return row;
  });
  m4Rows.set(id, next);
  const box = $(id);
  if (box.children.length !== rows.length || rows.some((row, i) => box.children[i] !== row)) box.replaceChildren(...rows);
}

function m4Row(row, title, lines, action) {
  const identity = JSON.stringify([title, lines, Boolean(action)]);
  if (row.dataset.content === identity) return;
  row.dataset.content = identity;
  const label = el(action ? 'button' : 'strong', action ? 'btn' : '', title);
  if (action) { label.type = 'button'; label.addEventListener('click', action); }
  row.replaceChildren(label, ...lines.map(line => el('p', '', line)));
}

function m4UpdateClocks() {
  if (!m4View) return;
  for (const item of m4Clocks) {
    const value = item.kind === 'session'
      ? `${m4Number(Math.max(0, item.deadline - m4View.time), 's')} remaining in simulation time`
      : item.deadline <= m4View.time ? 'Observation expired at the current simulation time' : '';
    if (item.node.textContent !== value) item.node.textContent = value;
  }
}

function m4RenderAssessment(assessment) {
  const available = Boolean(assessment);
  const d = assessment?.diagnostics || {};
  const c = assessment?.counts || {};
  m2Text('m4AssessmentStatus', available
    ? `${m4Label(assessment.disposition)} · assessed ${m4Clock(assessment.time)}${assessment.unavailable.length ? ` · ${m4Codes(assessment.unavailable)}` : ''}`
    : 'No retained assessment for the selected claim.');
  m2Hidden('m4GateDetails', !available);
  m2Hidden('m4WitnessDetails', !available);
  m2Metrics('m4AssessmentFields', available ? [
    ['Method', m4MethodLabel(assessment.method)], ['Direction', m4Number(assessment.direction)],
    ['Usable strength', m4Number(d.strength)], ['Positive mass', m4Number(d.positive_mass)], ['Negative mass', m4Number(d.negative_mass)],
    ['Conflict', m4Number(d.conflict)], ['Effective groups', m4Number(d.effective_groups)],
    ['Largest weight share', m4Number(d.largest_weight_share)], ['Full-coverage groups', m4Number(d.full_coverage_groups)],
    ['Leave-one-group-out', d.leave_one_out ? `[${d.leave_one_out.map(n => m4Number(n)).join(', ')}]` : 'Unavailable'],
    ['Raw observations', m4Number(c.raw)], ['Eligible observations', m4Number(c.eligible)],
    ['Distinct roots', m4Number(c.distinct_roots)], ['Groups', m4Number(c.groups)], ['Unknown', m4Number(c.unknown)],
    ['Excluded', m4Number(c.excluded)], ['Disputed groups', m4Number(d.disputed_groups)],
  ] : []);
  dvList('m4Gates', available && $('m4GateDetails').open ? [
    ...assessment.gates.map(gate => `${gate.name} · ${gate.passed ? 'pass' : 'fail'}`),
    ...c.exclusions.map(([reason, count]) => `${reason} · ${count}`), `Reasons · ${m4Codes(assessment.reasons)}`,
  ] : []);
  const show = available && $('m4WitnessDetails').open;
  m2Text('m4WitnessCount', show ? `${assessment.evidence.length} of ${c.raw} evidence records · ${assessment.groups.length} of ${c.groups} groups` : '');
  m4ListRows('m4Witnesses', show ? assessment.evidence : [], (entry, index) => `${entry.root ?? 'excluded'}-${index}`, (row, entry) => {
    m4Row(row, entry.source ? `${entry.source} / episode ${entry.episode} · ${entry.reading}` : entry.reason, entry.source ? [
      `Observation ${entry.observation} · root ${entry.root}`, `Direct ${m4Receipt(entry.origin)}`,
      ...(entry.relays || []).map(relay => `Relay copy ${m4Receipt(relay)}`),
      `Capture ${m4Clock(entry.capture)} · expires ${m4Clock(entry.expiry)}`, `${m4Scope(entry.scope)} · ${entry.interval.map(m4Clock).join(' to ')}`,
      `Quality ${m4Number(entry.quality)} · freshness ${m4Number(entry.freshness)} · weight ${m4Number(entry.weight)}`,
      `Direction ${entry.direction === 1 ? 'supporting' : entry.direction === -1 ? 'opposing' : 'unavailable'} · ${entry.reason} · group ${m4Number(entry.group)}`,
      `${entry.full_coverage ? 'Full applicable coverage' : 'Full coverage unavailable'} · ${m4Codes(entry.group_reasons)}`,
    ] : []);
    if (Number.isFinite(entry.expiry)) {
      if (!row.m4Expiry || row.m4Expiry !== row.lastElementChild) { row.m4Expiry = el('p', 'm2-meta'); row.append(row.m4Expiry); }
      m4Clocks.push({kind: 'witness', node: row.m4Expiry, deadline: entry.expiry});
    }
  });
  dvList('m4Groups', show ? assessment.groups.map(g => `Group ${g.id} · ${g.roots} roots · representative ${g.representative} · weight ${m4Number(g.weight)}${g.disputed ? ' · disputed' : ''} · ${m4Codes(g.reasons)}`) : []);
}

function renderM4Body() {
  const body = m4View?.body;
  m4Clocks.length = 0;
  const claims = body?.claims || [];
  const claim = claims.find(item => item.target === m4View.target);
  m4SelectOptions('m4Claim', claims.length ? claims.map(item => [item.target, `${item.id} · episode ${item.episode} · ${item.lifecycle}`]) : [['', 'No delivered claims']], m4View?.target);
  m2Text('m4ClaimStatus', claim ? `${m4Label(claim.state)}${claim.lifecycle === 'current' ? '' : ` · ${claim.lifecycle} record from this run`}`
    : m4View?.target ? 'Claim metadata is outside the retained window.' : 'No delivered claim for the selected vehicle.');
  m2Metrics('m4ClaimFields', claim ? [
    ['Identity', `${claim.source} / episode ${claim.episode} / ${claim.id}`], ['Semantic class', claim.semantic_class],
    ['Event', claim.event], ['Scope', m4Scope(claim.scope)], ['Asserted obstruction', claim.blocked ? 'Present' : 'Clear'],
    ...(claim.subject ? [['Asserted subject', claim.subject]] : []),
    ['Observation', m4Clock(claim.observed)], ['Validity', `${m4Clock(claim.valid_from)} to ${m4Clock(claim.expires)}`],
    ['Requested urgency', claim.urgency ? 'Requested' : 'None'],
    ['Critical authorization', claim.criticality ? `${claim.criticality.issuer} · ${claim.criticality.policy_revision} · ${claim.criticality.ingress_rsu} · ${m4Clock(claim.criticality.valid_from)} to ${m4Clock(claim.criticality.expires_at)}` : 'None'],
    ['Origin receipt', m4Receipt(claim.origin)], ['Relay receipts', claim.relays.map(m4Receipt).join(' · ') || 'None'],
    ['Supersedes', claim.supersedes || 'None'], ['Session', claim.session || 'None retained'],
  ] : []);
  const sessionRow = (row, item, history) => {
    m4Row(row, `${item.claim_id} · ${item.source} · ${item.id}`, [
      `${m4Route(item.route)} · ${item.priority} · episode ${item.episode} · ${m4Label(history ? item.disposition : item.state)}`,
      history ? `${m4Clock(item.start)} to ${m4Clock(item.completed)} · ${m4Number(item.completed-item.start, 's')} · ${item.query_count ? 'active collection' : 'passive only'}`
        : `Created ${m4Clock(item.start)} · deadline ${m4Clock(item.deadline)} · assessment ${m4Label(item.disposition)}`,
      `${item.passive} passive roots · ${item.query_count} queries · ${item.outstanding} outstanding · ${m4MethodLabel(item.method)}`,
      ...item.queries.map(q => `${q.witness_id} / episode ${q.episode} · ${q.delivery} · reply ${q.reply || 'pending'} · deadline ${m4Clock(q.deadline)}`),
      m4Codes(item.reasons),
    ], () => m4OpenClaim(item.source, item.target));
    if (!history) {
      if (!row.m4Remaining || row.m4Remaining !== row.lastElementChild) { row.m4Remaining = el('p', 'm2-meta'); row.append(row.m4Remaining); }
      m4Clocks.push({kind: 'session', node: row.m4Remaining, deadline: item.deadline});
    }
  };
  const sessions = body?.sessions || [], outcomes = body?.outcomes || [], handoffs = body?.handoffs || [];
  m2Text('m4SessionsEmpty', sessions.length ? '' : 'No live sessions.');
  m2Text('m4HistoryEmpty', outcomes.length ? `Historical outcomes · current run ${m4View.generation}.` : 'No completed or closed sessions.');
  m2Text('m4HandoffsEmpty', handoffs.length ? '' : 'No other retained handoffs.');
  m4ListRows('m4Sessions', sessions, item => item.id, (row, item) => sessionRow(row, item, false));
  m4ListRows('m4History', outcomes, item => item.id, (row, item) => sessionRow(row, item, true));
  m4ListRows('m4Handoffs', handoffs, (item, i) => `${item.candidate_id}-${i}`, (row, item) => m4Row(row, item.disposition,
    [`${item.vehicle_id} / episode ${item.presence_episode} · ${m4Route(item.route)} · ${m4Clock(item.received_at)}`,
      `Candidate ${item.candidate_id}${item.claim_key ? ` · claim ${item.claim_key.claim_id}` : ''}`]));
  m4RenderAssessment(body?.assessment);
}

function renderM4Panel() {
  if (!m4Visible()) return;
  const view = m4View;
  const active = view?.settings.active;
  m2Text('m4Status', m4Error || (active ? (active.live ? `Live verification enabled · ${view.running ? 'running' : 'paused'}`
    : 'Live verification disabled. Delivered claim inspection is available when structured messages are enabled.') : 'Waiting for M4 state.'));
  renderM4Settings();
  const u = view?.usage, l = view?.limits, c = view?.counters;
  m2Metrics('m4Usage', view ? [
    ['Method', m4MethodLabel(active.method)], ['Live sessions', `${u.sessions} / ${l.sessions}`],
    ['Outstanding', String(u.outstanding)], [`Query offers · ${l.window} s`, `${u.queries} / ${l.queries}`],
    ['Offered bytes', `${u.offered_bytes} / ${l.offered_bytes}`], ['Accepted reply bytes', `${u.accepted_bytes} / ${l.accepted_bytes}`],
  ] : []);
  m2Metrics('m4Totals', view ? [
    ['Passive completions', c.passive_only_completions || 0], ['Active sessions', c.active_collection_sessions || 0],
    ['Queries offered', c.query_offers || 0], ['Queries delivered', c.queries_delivered || 0], ['Replies delivered', c.replies_delivered || 0],
    ['Unknown or unavailable', (c['reply.unknown'] || 0)+(c.witness_unavailable || 0)], ['Timeouts', c.query_timeouts || 0],
    ['Capacity rejections', c.capacity_rejections || 0], ['Budget deferrals', (c.budget_deferrals || 0)+(c.session_capacity_deferrals || 0)],
    ['Completed', c['terminal.COMPLETED'] || 0], ['Expired', c['terminal.EXPIRED'] || 0], ['Cancelled', c['terminal.CANCELLED'] || 0],
  ].map(([label,value]) => [label, String(value)]) : []);
  const token = view?.token ?? null;
  if (token !== m4RenderedToken) { m4RenderedToken = token; renderM4Body(); }
  m4UpdateClocks();
}

function initializeM4() {
  makeVehicleOptions($('m4Vehicle'));
  $('m4Vehicle').value = selectedVehicle;
  $('m4Vehicle').addEventListener('change', () => selectInspectionVehicle($('m4Vehicle').value));
  $('m4Claim').addEventListener('change', () => m4Invalidate('Loading selected claim.', $('m4Claim').value || null));
  for (const id of [...Object.values(m4Options), 'm4Method']) $(id).addEventListener('change', syncM4Settings);
  $('m4SettingsForm').addEventListener('submit', event => {
    event.preventDefault();
    void guarded(async () => {
      const pending = m4ReadSettings();
      m4Saving = true;
      syncM4Settings();
      try {
        const settings = await requestJSON('/api/m4/settings', pending);
        if (m4View) m4View = {...m4View, settings};
      } finally { m4Saving = false; renderM4Panel(); }
    }, 'M4 settings saved for the next run.');
  });
  for (const id of ['m4GateDetails', 'm4WitnessDetails']) $(id).addEventListener('toggle', () => {
    if (m4Visible()) { renderM4Body(); m4UpdateClocks(); }
  });
  $('m4ScenarioSettings').addEventListener('toggle', () => {
    if (!$('m4ScenarioSettings').open || m4Catalogue || m4Loading) return;
    m4Loading = true;
    void guarded(async () => {
      try {
        const response = await fetch('/api/m4/scenarios');
        if (!response.ok) throw new Error('Scenario catalogue unavailable');
        m4Catalogue = (await response.json()).scenarios;
        m4SelectOptions('m4Scenario', Object.entries(m4Catalogue));
      } finally { m4Loading = false; syncM4Settings(); }
    });
  });
  $('m4ScenarioForm').addEventListener('submit', event => {
    event.preventDefault();
    const scenario = $('m4Scenario').value;
    void guarded(async () => {
      await post('/api/m4/scenario', {scenario});
      m2Text('m4ScenarioStatus', `Started ${m4Catalogue[scenario]}.`);
    });
  });
}
