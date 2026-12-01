/* Read-only Stage 3 evidence and queue, carried by the existing state poll. */
'use strict';

const dvOptions = {observer: 'dvObserverSetting', scheduler: 'dvSchedulerSetting'};
const dvRoutes = {
  critical_claim: 'Critical claim', elevated_doubt: 'Elevated doubt', low_doubt_audit: 'Low-doubt audit',
};
const dvLaneLabels = {critical: 'Critical', behavioral: 'Behavioral', audit: 'Audit'};
let dvView = null;
let dvEpoch = 0;
let dvError = '';
let dvSettingsKey = '';
let dvSaving = false;
let dvCandidateId = null;
let dvRowToken = null;
const dvRows = new Map();

function dvVisible() {
  return currentTab === 'doubt' && !document.hidden;
}

function dvInvalidate(message = '') {
  dvEpoch++;
  dvView = null;
  dvCandidateId = null;
  dvRowToken = null;
  dvRows.clear();
  dvError = message;
  if (dvVisible()) renderDoubtDashboard();
}

function dvPollRequest() {
  if (!dvVisible() || runMutationCount) return null;
  const params = new URLSearchParams({dv_vehicle: selectedVehicle});
  if (dvView?.doubt) params.set('dv_doubt', dvView.doubt_token);
  if (dvView?.queue) params.set('dv_queue', dvView.queue_token);
  return {path: `/api/state?${params}`, vehicle: selectedVehicle, epoch: dvEpoch, projection: 'doubt'};
}

function dvCurrent(request) {
  return request?.projection === 'doubt' && dvVisible() && !runMutationCount
    && request.epoch === dvEpoch && request.vehicle === selectedVehicle;
}

function acceptDoubtDashboard(request, value) {
  if (!dvCurrent(request)) return;
  if (value?.schema !== 'marsnet.doubt_verification.dashboard.v1' || value.vehicle !== request.vehicle
      || !value.settings?.active || !value.settings?.next_run || !value.parameters
      || !Number.isFinite(value.time) || !Number.isInteger(value.generation)) {
    dvInvalidate('Doubt and verification snapshot unavailable.');
    return;
  }
  const previous = dvView?.session === value.session ? dvView : null;
  if (previous && (value.generation < previous.generation
      || (value.generation === previous.generation && value.time < previous.time))) return;
  const sameRun = previous?.generation === value.generation;
  if (!sameRun || (previous?.presence_episode !== value.presence_episode && previous?.doubt)) {
    dvCandidateId = null;
  }
  if (!sameRun) {
    dvRows.clear();
    dvRowToken = null;
  }
  const doubt = value.doubt ?? (sameRun && value.doubt_token === previous.doubt_token ? previous.doubt : null);
  const queue = value.queue ?? (sameRun && value.queue_token === previous.queue_token ? previous.queue : null);
  const validDoubt = value.active && value.doubt_token && doubt?.schema === 'marsnet.behavioral_doubt.v1'
    && doubt.vehicle === request.vehicle && doubt.episode === value.presence_episode && doubt.m2 && doubt.m3;
  const validQueue = value.queue_token && queue?.schema === 'marsnet.verification_scheduler.v1'
    && Array.isArray(queue.pending) && Array.isArray(queue.recent) && queue.totals && queue.lanes && value.budget;
  dvView = {...value, doubt: validDoubt ? doubt : null, queue: validQueue ? queue : null};
  dvError = '';
  renderDoubtDashboard();
}

function dvNumber(value, unit = '') {
  return m2Value(value, unit, 'Unavailable');
}

function dvClock(value) {
  return Number.isFinite(value) ? `T+${m2Value(value, 's')}` : 'Time unavailable';
}

function dvCodes(codes) {
  return Array.isArray(codes) && codes.length ? codes.join(' · ') : 'None reported';
}

function dvFamilyState(family) {
  if (Number.isFinite(family.score)) return 'Eligible';
  const reasons = family.reason_codes || [];
  if (reasons.some(reason => reason.startsWith('STALE_'))) return 'Stale evidence';
  if (reasons.includes('CONTEXT_TRANSITION') || reasons.includes('RECONNECT_CONTEXT_PENDING')) return 'Context transition';
  if (['INSUFFICIENT_BASELINE', 'INSUFFICIENT_VOLUME_SUPPORT', 'REFERENCE_SCOPE_EXCLUDED']
    .some(reason => reasons.includes(reason))) return 'Insufficient reference support';
  return 'Unsupported';
}

function dvList(id, lines) {
  const list = $(id);
  while (list.children.length < lines.length) list.append(el('li'));
  [...list.children].forEach((node, index) => {
    const line = lines[index];
    if (node.hidden !== (line === undefined)) node.hidden = line === undefined;
    if (line !== undefined && node.textContent !== line) node.textContent = line;
  });
}

function syncDoubtSettings() {
  const observer = $('dvObserverSetting');
  const scheduler = $('dvSchedulerSetting');
  if (!observer.checked && scheduler.checked) scheduler.checked = false;
  const locked = dvSaving || !dvView;
  const unchanged = locked || Object.entries(dvOptions).every(
    ([key, id]) => $(id).checked === dvView.settings.next_run[key]);
  for (const [node, disabled] of [
    [observer, locked], [scheduler, locked || !observer.checked], [$('dvSaveSettings'), unchanged],
  ]) {
    if (node.disabled !== disabled) node.disabled = disabled;
  }
}

function renderDoubtSettings(view) {
  if (view && !dvSaving) {
    const {active, next_run: next} = view.settings;
    const key = JSON.stringify(next);
    if (key !== dvSettingsKey) {
      dvSettingsKey = key;
      for (const [name, id] of Object.entries(dvOptions)) $(id).checked = next[name];
    }
    const changed = Object.keys(dvOptions).some(name => active[name] !== next[name]);
    const stateLabel = active.scheduler ? 'Observer and scheduler active' : active.observer ? 'Observer active' : 'Disabled';
    m2Text('dvSettingsState', `· ${stateLabel}${changed ? ' · changes pending' : ''}`);
  } else if (!view) m2Text('dvSettingsState', '');
  const sources = view?.prerequisites;
  m2Text('dvPrerequisites', sources ? [
    `M2 collection ${sources.m2?.collection ? 'on' : 'off'}`,
    `preprocessing ${sources.m2?.preprocessing ? 'on' : 'off'}`,
    `structured evidence ${sources.m2?.evidence ? 'on' : 'off'}`,
    `M3 ${sources.m3 ? 'on' : 'off'}`,
  ].join(' · ') : '');
  syncDoubtSettings();
  m2Hidden('dvParameters', !view);
  if (!view || !$('dvParameters').open) return;
  const p = view.parameters;
  m2Metrics('dvParameterValues', [
    ['Elevated threshold', dvNumber(p.elevated_threshold)], ['Distinct observations', dvNumber(p.elevated_observations)],
    ['Low-doubt threshold', dvNumber(p.low_doubt_threshold)], ['Audit probability', dvNumber(p.audit_probability * 100, '%')],
    ['Audit interval', dvNumber(p.audit_interval, 's')], ['Queue capacity', dvNumber(p.pending_capacity)],
    ['Per-vehicle capacity', dvNumber(p.pending_per_vehicle)], ['Dispatch interval', dvNumber(p.budget_interval, 's')],
    ['Global dispatch budget', dvNumber(p.dispatch_budget)], ['Per-vehicle dispatch budget', dvNumber(p.dispatch_per_vehicle)],
    ['Audit dispatch budget', dvNumber(p.audit_budget)], ['Maximum candidate lifetime', dvNumber(p.candidate_lifetime, 's')],
  ]);
}

function renderDoubtEvidence(view, doubt) {
  const traffic = doubt.traffic;
  const reference = traffic?.baseline;
  const sample = traffic ? [
    traffic.evidence_id, `${dvClock(traffic.window_start)} to ${dvClock(traffic.window_end)}`,
    `age ${dvNumber(view.time - traffic.window_end, 's')}`,
    `coverage ${dvNumber(traffic.quality.coverage * 100, '%')}`,
    reference?.scope ? `${reference.scope} reference · ${reference.version} · updated ${dvClock(reference.updated_at)} · age ${dvNumber(view.time - reference.updated_at, 's')} · ${reference.sample_count} samples`
      : 'Reference unavailable',
  ].join(' · ') : 'M2 observation unavailable in the current context.';
  m2Text('dvTrafficEvidence', sample);
  m2Text('dvTrafficVolume', (traffic?.features || []).map(feature =>
    `${feature.name === 'outgoing_pps' ? 'Outgoing packet rate' : 'Outgoing byte rate'} ${dvNumber(feature.raw, feature.unit)} · deviation ${dvNumber(feature.deviation)}`
  ).join(' · '));
  const checks = doubt.physical || [];
  m2Text('dvPhysicalSummary', checks.length
    ? `Showing ${checks.length} of ${doubt.physical_count} fresh physical observations`
    : 'No fresh physical observations.');
  dvList('dvPhysical', checks.map(item =>
    `${item.kind} · receipt ${dvClock(item.received_at)} · age ${dvNumber(view.time - item.received_at, 's')} · report ${dvClock(item.report_time)} · severity ${dvNumber(item.severity)}`
    + (item.anchor_time === null ? '' : ` · anchor ${dvClock(item.anchor_time)}`)
    + (item.source_reason ? ` · ${item.source_reason}` : '')));
  const diagnostic = doubt.physical_diagnostic;
  m2Text('dvDiagnostic', diagnostic ? `${diagnostic.kind} · ${dvClock(diagnostic.received_at)}` : '');
}

function renderDoubtPanel(view) {
  const doubt = view?.doubt;
  const status = !view ? dvError || 'Waiting for simulation state.'
    : !view.settings.active.observer ? 'Behavioral doubt observer is disabled.'
      : !view.active ? 'This vehicle is inactive.'
        : !doubt ? 'Doubt snapshot unavailable.'
          : doubt.behavioral_doubt === null ? 'Doubt unavailable · no eligible evidence'
            : doubt.evidence_gap > 0 ? 'Doubt based on partial evidence' : 'Both evidence families available';
  m2Text('dvDoubtStatus', status);
  m2Hidden('dvDoubtData', !doubt);
  m2Text('dvContext', doubt
    ? `${doubt.rsu || 'Out of RSU range'} · ${doubt.region || 'Region unavailable'} · Episode ${doubt.episode} · Evaluated ${dvClock(view.evaluated_at)}`
    : view && !view.active ? 'Vehicle inactive' : '');
  if (!doubt) return;
  const interval = doubt.sensitivity_interval;
  m2Metrics('dvScores', [
    ['Behavioral doubt', dvNumber(doubt.behavioral_doubt)], ['Evidence gap', dvNumber(doubt.evidence_gap)],
    ['Diagnostic mean', dvNumber(doubt.diagnostic_mean)],
    ['Missing-input sensitivity of mean', Array.isArray(interval) ? `[${dvNumber(interval[0])}, ${dvNumber(interval[1])}]` : 'Unavailable'],
  ]);
  m2Metrics('dvFamilies', [
    ['M2 outgoing-volume anomaly', `${dvNumber(doubt.m2.score)} · ${dvFamilyState(doubt.m2)}`],
    ['M3 physical inconsistency', `${dvNumber(doubt.m3.score)} · ${dvFamilyState(doubt.m3)}`],
  ]);
  m2Text('dvM2Reasons', `M2 · ${dvCodes(doubt.m2.reason_codes)}`);
  m2Text('dvM3Reasons', `M3 · ${dvCodes(doubt.m3.reason_codes)}`);
  if ($('dvSupport').open) renderDoubtEvidence(view, doubt);
}

function dvCandidateType(candidate) {
  return candidate.kind === 'claim_request' ? 'Claim request' : 'Vehicle advisory';
}

function dvCandidateRow(candidate) {
  const row = el('tr');
  const labels = ['Candidate', 'Route and lane', 'Doubt', 'Gap', 'Lifetime', 'Reasons'];
  const cells = labels.map(label => {
    const cell = el('td');
    cell.dataset.label = label;
    row.append(cell);
    return cell;
  });
  const button = el('button', 'btn btn-ghost small', `${candidate.vehicle_id} · ${dvCandidateType(candidate)}`);
  button.type = 'button';
  button.setAttribute('aria-controls', 'dvCandidateInspector');
  button.addEventListener('click', () => {
    dvCandidateId = candidate.candidate_id;
    renderDoubtDashboard();
  });
  cells[0].append(button);
  if (candidate.kind === 'claim_request' && candidate.claim_id) cells[0].append(el('small', '', candidate.claim_id));
  cells[1].append(el('span', `dv-lane ${candidate.lane}`, dvLaneLabels[candidate.lane] || candidate.lane),
    el('small', '', dvRoutes[candidate.route] || candidate.route));
  cells[2].textContent = dvNumber(candidate.behavioral_doubt);
  cells[3].textContent = dvNumber(candidate.evidence_gap);
  cells[4].append(el('span', '', `Created ${dvClock(candidate.created_at)}`),
    el('small', '', `Expires ${dvClock(candidate.expires_at)}`));
  cells[5].textContent = dvCodes(candidate.reason_codes);
  return {row, button};
}

function renderCandidateInspector(queue) {
  const selected = queue.pending.find(item => item.candidate_id === dvCandidateId);
  m2Hidden('dvCandidateInspector', !selected);
  const outcome = dvCandidateId === null ? null : queue.recent.find(event => event.candidate_id === dvCandidateId);
  m2Text('dvCandidateStatus', selected ? 'Pending investigation' : dvCandidateId === null ? ''
    : outcome && outcome.outcome !== 'admitted' ? `${outcome.outcome.replaceAll('_', ' ')} · ${outcome.reason}`
      : 'The selected candidate is no longer in the displayed pending queue.');
  if (!selected) return;
  m2Text('dvCandidateTitle', `${selected.vehicle_id} · ${dvCandidateType(selected)} #${selected.candidate_id}`);
  const scope = selected.claim_scope;
  m2Text('dvCandidateProvenance', [
    `Run ${selected.run_id} · episode ${selected.presence_episode}`,
    `evaluated ${dvClock(selected.evaluated_at)}`,
    `basis ${selected.priority_basis}`,
    selected.claim_id ? `claim ${selected.claim_id}` : '',
    scope ? `scope ${[scope.rsu, scope.region].filter(Boolean).join(' / ') || 'vehicle'}` : '',
    selected.audit_interval_index !== null ? `audit interval ${selected.audit_interval_index}` : '',
  ].filter(Boolean).join(' · '));
  dvList('dvCandidateEvidence', selected.evidence_refs.map(ref =>
    `${ref.family.toUpperCase()} ${ref.identity} · ${dvClock(ref.observed_from)} to ${dvClock(ref.observed_at)} · expires ${dvClock(ref.expires_at)}`
    + (Number.isFinite(ref.reported_at) ? ` · report ${dvClock(ref.reported_at)}` : '')));
}

function renderDoubtQueue(view) {
  const queue = view?.queue;
  m2Text('dvQueueStatus', !view ? dvError || 'Waiting for simulation state.'
    : !view.settings.active.scheduler ? 'Verification scheduler is disabled.'
      : !queue ? 'Scheduler snapshot unavailable.'
        : `${queue.pending_count} of ${view.parameters.pending_capacity} pending${view.running ? '' : ' · paused'}`);
  m2Hidden('dvQueueData', !queue);
  m2Hidden('dvPendingPanel', !queue);
  if (!queue) return;
  m2Text('dvLanes', Object.entries(dvLaneLabels).map(([key, label]) => `${label} ${queue.lanes[key] ?? 0}`).join(' · '));
  const budget = view.budget;
  const period = view.parameters.budget_interval;
  m2Text('dvInterval', `Current dispatch interval · ${dvClock(budget.interval_index * period)} to ${dvClock((budget.interval_index + 1) * period)}`);
  m2Metrics('dvBudgets', [
    ['Global dispatches', `${dvNumber(budget.global_used)} / ${view.parameters.dispatch_budget}`],
    ['Selected vehicle dispatches', `${dvNumber(budget.vehicle_used)} / ${view.parameters.dispatch_per_vehicle}`],
    ['Audit dispatches', `${dvNumber(budget.audits_used)} / ${view.parameters.audit_budget}`],
  ]);
  m2Metrics('dvTotals', [
    ['Admitted', dvNumber(queue.totals.admitted ?? 0)], ['Duplicates', dvNumber(queue.totals.duplicate ?? 0)],
    ['Expired', dvNumber(queue.totals.expired ?? 0)], ['Capacity rejected', dvNumber(queue.totals.capacity_rejected ?? 0)],
    ['Budget deferred', dvNumber(queue.totals.budget_deferred ?? 0)], ['Dispatched', dvNumber(queue.totals.dispatched ?? 0)],
  ]);
  m2Text('dvPendingStatus', queue.pending.length ? `Showing ${queue.pending.length} of ${queue.pending_count} in dispatch order. Scores reflect admission.`
    : 'No candidates are pending.');
  m2Hidden('dvPendingTable', !queue.pending.length);
  if (dvRowToken !== view.queue_token) {
    const retained = new Set(queue.pending.map(item => item.candidate_id));
    for (const id of dvRows.keys()) if (!retained.has(id)) dvRows.delete(id);
    const rows = queue.pending.map(item => {
      if (!dvRows.has(item.candidate_id)) dvRows.set(item.candidate_id, dvCandidateRow(item));
      return dvRows.get(item.candidate_id).row;
    });
    const container = $('dvPendingRows');
    if (rows.length !== container.children.length || rows.some((row, index) => row !== container.children[index])) {
      container.replaceChildren(...rows);
    }
    dvRowToken = view.queue_token;
  }
  for (const [id, {button}] of dvRows) {
    const pressed = String(id === dvCandidateId);
    if (button.getAttribute('aria-pressed') !== pressed) button.setAttribute('aria-pressed', pressed);
  }
  renderCandidateInspector(queue);
  if ($('dvRecent').open) {
    m2Text('dvRecentStatus', queue.recent.length ? 'Newest decisions first.' : 'No scheduler decisions recorded.');
    dvList('dvRecentDecisions', queue.recent.map(event =>
      `${dvClock(event.time)} · ${event.vehicle_id} · ${event.outcome.replaceAll('_', ' ')} · ${event.reason}`));
  }
}

function renderDoubtDashboard() {
  if (!dvVisible()) return;
  renderDoubtSettings(dvView);
  renderDoubtPanel(dvView);
  renderDoubtQueue(dvView);
}

function initializeDoubtDashboard() {
  makeVehicleOptions($('dvVehicle'));
  $('dvVehicle').addEventListener('change', event => {
    selectInspectionVehicle(event.currentTarget.value);
    dvInvalidate();
  });
  for (const id of ['dvSupport', 'dvRecent', 'dvParameters']) {
    $(id).addEventListener('toggle', event => {
      if (event.currentTarget.open) renderDoubtDashboard();
    });
  }
  $('dvSettingsForm').addEventListener('change', syncDoubtSettings);
  $('dvSettingsForm').addEventListener('submit', async event => {
    event.preventDefault();
    if ($('dvSaveSettings').disabled) return;
    const settings = Object.fromEntries(Object.entries(dvOptions).map(([key, id]) => [key, $(id).checked]));
    dvSaving = true;
    syncDoubtSettings();
    try {
      const result = await requestJSON('/api/doubt/settings', settings);
      dvEpoch++;
      if (dvView) dvView = {...dvView, settings: result};
      m2Text('dvSettingsMessage', 'Settings saved.');
    } catch (error) {
      m2Text('dvSettingsMessage', error.message);
    } finally {
      dvSaving = false;
      if (dvVisible()) renderDoubtDashboard();
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (currentTab === 'doubt') dvInvalidate();
  });
}
