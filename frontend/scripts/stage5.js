/* Selected, local Stage 5 state from the shared dashboard poll. */
'use strict';

let stage5Epoch = 0;
let stage5View = null;
let stage5Pending = null;
let stage5Saving = false;
const stage5Fields = new Map();
const stage5Labels = {
  STATIC_FALLBACK: 'Deterministic fallback',
  PROVISIONAL_ROUTINE_VALID_RATIO_ROR_UNAVAILABLE: 'Routine valid ratio · regional inputs unavailable',
  STATIC_FALLBACK_ROR_UNAVAILABLE: 'Deterministic fallback · regional inputs unavailable',
  PROVISIONAL_LONG_STABILITY: 'Provisional long-term stability',
  REGIONAL_RF: 'Regional random forest',
  ROUTINE_BEHAVIOR: 'routine behavioral evidence',
  CACHED_RF_CORRECTION: 'cached random forest correction',
  RESTORED_MODELED_ID: 'Modeled identity restored',
  DELIVERED_M3_PHYSICAL_CHECK: 'Delivered M3 physical check',
};

function stage5Visible() { return currentTab === 'stage5' && !document.hidden; }
function stage5PollRequest() {
  if (!stage5Visible() || runMutationCount) return null;
  return {projection: 'stage5', epoch: stage5Epoch, vehicle: selectedVehicle,
    path: `/api/state?stage5_vehicle=${encodeURIComponent(selectedVehicle)}`};
}
function stage5Current(request) {
  return stage5Visible() && !runMutationCount && request?.projection === 'stage5'
    && request.epoch === stage5Epoch && request.vehicle === selectedVehicle;
}
function stage5Invalidate(text = 'Waiting for simulation state.') {
  stage5Epoch++;
  stage5View = null;
  stage5Pending = null;
  if (!stage5Visible()) return;
  m2Text('stage5Status', text);
  $('stage5Save').disabled = true;
  for (const id of ['stage5Candidate', 'stage5Region']) {
    $(id).replaceChildren();
    stage5Fields.delete(id);
  }
}
const stage5Value = value => m2Value(value, '', 'Unavailable');
const stage5Code = code => code?.split('+').map(part => stage5Labels[part] || part.toLowerCase().replaceAll('_', ' ')).join(' + ') || 'Unavailable';

function stage5Display(id, entries) {
  let cache = stage5Fields.get(id);
  if (!cache) {
    cache = new Map(entries.map(([label]) => [label, el('dd')]));
    $(id).replaceChildren(...entries.map(([label]) => {
      const row = el('div');
      row.append(el('dt', '', label), cache.get(label));
      return row;
    }));
    stage5Fields.set(id, cache);
  }
  for (const [label, content] of entries) {
    const cell = cache.get(label);
    if (cell.textContent !== content) cell.textContent = content;
  }
}

function acceptStage5(request, value) {
  if (!stage5Current(request)) return;
  if (value?.schema !== 'marsnet.stage5.candidate.v1' || value.vehicle !== request.vehicle
      || typeof value.settings?.next_run !== 'boolean' || !Number.isFinite(value.time)
      || !Number.isInteger(value.generation)) {
    stage5Invalidate('Stage 5 snapshot unavailable.');
    return;
  }
  if (stage5View?.session === value.session && (value.generation < stage5View.generation
      || (value.generation === stage5View.generation && value.time < stage5View.time))) return;
  stage5View = value;
  if (stage5Pending !== value.settings.next_run && !stage5Saving) {
    stage5Pending = value.settings.next_run;
    $('stage5Enabled').checked = stage5Pending;
  }
  $('stage5Save').disabled = stage5Saving;
  const c = value.candidate;
  const r = value.regional;
  let status = value.settings.enabled ? `Candidate calculation active · ${value.baseline} enforcement` : 'Stage 5 is disabled.';
  if (value.settings.enabled && !value.physical_checks) status += ' · M3 physical checks disabled';
  if (value.settings.enabled && !c) status += ' · Vehicle unavailable';
  if (value.settings.enabled !== value.settings.next_run) status += ' · A change is saved for the next run';
  m2Text('stage5Status', status);
  stage5Display('stage5Candidate', [
    ['Candidate score', stage5Value(c?.score)], ['Initial or restored score', stage5Value(c?.initial_score)],
    ['Aged confidence', stage5Value(value.confidence_now)], ['Effective evidence', stage5Value(value.effective_now)],
    ['Alpha', stage5Value(c?.alpha)], ['Alpha source', stage5Code(c?.alpha_source)],
    ['Beta', stage5Value(c?.beta)], ['Beta source', stage5Code(c?.beta_source)],
    ['K', stage5Value(c?.k)], ['K source', stage5Code(c?.k_source)],
    ['Signed behavior', stage5Value(c?.behavior)], ['Observation coverage', stage5Value(c?.coverage)],
    ['Short-term stability', stage5Value(c?.stability_short)], ['Long-term stability', stage5Value(c?.stability_long)],
    ['Confidence half-life (s)', stage5Value(c?.half_life)], ['Identity basis', stage5Code(c?.identity)],
    ['Evidence source', stage5Code(c?.behavioral_source)], ['Last update', stage5Code(c?.outcome)],
    ['Assessment time (s)', stage5Value(c?.updated_at)], ['Evidence age (s)', c ? stage5Value(value.time-c.updated_at) : 'Unavailable'],
  ]);
  const total = channel => channel ? Object.values(channel.outcomes).reduce((sum, count) => sum+count, 0) : null;
  stage5Display('stage5Region', [
    ['Current region', value.current_region ?? 'Unavailable'], ['Weighted exposure (vehicle-hours)', stage5Value(r?.exposure_hours)],
    ['Incident rate per 1,000 hours', stage5Value(r?.rate_per_1000_hours)], ['Region status', stage5Code(r?.status)],
    ['Region publication time (s)', stage5Value(r?.observed_at)], ['Model version', value.model_version ?? 'Unavailable'],
    ['Routine observations', stage5Value(value.routine_count)], ['Targeted outcomes', stage5Value(total(value.channels?.targeted))],
    ['Audit outcomes', stage5Value(total(value.channels?.audit))], ['Alpha inference calls', stage5Value(value.inferences?.alpha)],
    ['Beta inference calls', stage5Value(value.inferences?.beta)],
    ['Skipped inference batches', stage5Value(value.inferences?.skipped_batches)],
  ]);
}

function initializeStage5() {
  makeVehicleOptions($('stage5Vehicle'));
  $('stage5Vehicle').addEventListener('change', event => selectInspectionVehicle(event.target.value));
  $('stage5Settings').addEventListener('submit', async event => {
    event.preventDefault();
    if (stage5Saving || !stage5View) return;
    stage5Saving = true;
    $('stage5Save').disabled = true;
    try {
      const saved = await requestJSON('/api/stage5/settings', {enabled: $('stage5Enabled').checked});
      stage5Pending = saved.next_run;
      toast('Stage 5 settings saved for the next run');
    } catch (error) {
      toast(error.message, true);
    } finally {
      stage5Saving = false;
      $('stage5Save').disabled = !stage5View;
    }
  });
}
