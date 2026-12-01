/* Selected-vehicle M2 observations, carried by the existing state poll. */
'use strict';

const m2StatusLabels = {
  collection_disabled: 'Traffic collection is disabled for this run.',
  preprocessing_disabled: 'Preprocessing is disabled for this run.',
  vehicle_unavailable: 'This vehicle is absent from the simulation.',
  awaiting_observation: 'Waiting for the first eligible observation.',
  context_transition: 'Context transition. Waiting for a medium window in the current context.',
  stale_evidence: 'The latest medium-window evidence is stale. Waiting for a fresh sample.',
};
const m2QualityLabels = {
  complete: 'Complete observation',
  warming_up: 'Insufficient observations for a complete window',
  truncated: 'Truncated observation',
  inactive: 'Vehicle absent',
};
const m2ReferenceLabels = {
  insufficient_reference: 'Insufficient baseline',
  stale_reference: 'Stale reference',
  context_transition: 'Context transition',
  overlaps_fit_period: 'Observation overlaps reference fitting period',
  invalid_features: 'Invalid measurements',
};
const m2FeatureLabels = {
  outgoing_pps: 'Outgoing packet rate',
  outgoing_Bps: 'Outgoing byte rate',
  incoming_pps: 'Incoming packet rate',
  outgoing_burstiness: 'Outgoing burstiness',
  outgoing_peer_share: 'Outgoing destination concentration',
  outgoing_mean_size: 'Outgoing mean packet size',
  outgoing_safety_pps: 'Outgoing safety packet rate',
};
const m2OptionInputs = {
  collection: 'm2CollectionSetting',
  preprocessing: 'm2PreprocessingSetting',
  evidence: 'm2EvidenceSetting',
};
const m2Number = new Intl.NumberFormat('en-US', {maximumSignificantDigits: 5});
let m2View = null;
let m2Epoch = 0;
let m2MutationCount = 0;
let m2Error = '';
let m2SettingsKey = '';
let m2Saving = false;

function m2Value(value, unit = '', unavailable = 'Missing') {
  if (!Number.isFinite(value)) return unavailable;
  const number = value !== 0 && Math.abs(value) < .0001 ? value.toExponential(2) : m2Number.format(value);
  return unit ? `${number} ${unit}` : number;
}

function m2Visible() {
  return currentTab === 'm2' && !document.hidden;
}

function m2Invalidate(message = '') {
  m2Epoch++;
  m2View = null;
  m2Error = message;
  if (m2Visible()) renderM2();
}

function m2PollRequest() {
  if (!m2Visible() || m2MutationCount) return null;
  const params = new URLSearchParams({m2_vehicle: selectedVehicle});
  if (m2View?.raw) params.set('m2_raw', m2View.raw_token);
  if (m2View?.sample) params.set('m2_sample', m2View.sample_token);
  return {path: `/api/state?${params}`, vehicle: selectedVehicle, epoch: m2Epoch};
}

function m2Current(request) {
  return request && m2Visible() && !m2MutationCount
    && request.epoch === m2Epoch && request.vehicle === selectedVehicle;
}

function acceptM2(request, value) {
  if (!m2Current(request)) return;
  if (value?.schema !== 'marsnet.m2.dashboard.v1' || value.vehicle !== request.vehicle
      || !value.settings?.active || !value.settings?.next_run || !Number.isFinite(value.time)) {
    m2Invalidate('M2 traffic snapshot unavailable.');
    return;
  }
  const previous = m2View?.session === value.session ? m2View : null;
  if (previous && (value.generation < previous.generation
      || (previous.generation === value.generation && value.time < previous.time))) return;
  const raw = value.raw ?? (value.raw_token && value.raw_token === previous?.raw_token ? previous.raw : null);
  const sample = value.sample ?? (value.sample_token && value.sample_token === previous?.sample_token ? previous.sample : null);
  const validSample = sample?.vehicle === request.vehicle && sample.feature_schema === 'marsnet.m2.preprocessing.v1'
    && (!sample.evidence_schema || sample.evidence_schema === 'marsnet.m2.evidence.v1')
    && sample.window === 'medium' && Array.isArray(sample.features) && sample.features.length > 0
    && sample.features.every(field => typeof field?.name === 'string')
    && sample.baseline && sample.quality;
  m2View = {...value, raw: value.active && value.raw_token && raw?.windows ? raw : null,
    sample: value.active && value.sample_token && value.sample_status === 'available' && validSample ? sample : null};
  m2Error = '';
  renderM2();
}

function m2Text(id, value) {
  const node = $(id);
  if (node.textContent !== value) node.textContent = value;
}

function m2Hidden(id, hidden) {
  const node = $(id);
  if (node.hidden !== hidden) node.hidden = hidden;
}

function m2Metrics(id, metrics) {
  const list = $(id);
  if (!list.children.length) {
    for (const [label] of metrics) {
      const row = el('div');
      row.append(el('dt', '', label), el('dd'));
      list.append(row);
    }
  }
  metrics.forEach(([, value], index) => {
    const cell = list.children[index].lastElementChild;
    if (cell.textContent !== value) cell.textContent = value;
  });
}

function renderM2Raw(view) {
  const window = view?.raw?.windows[$('m2Window').value];
  const direction = $('m2Direction').value;
  const data = window?.[direction];
  const status = data ? m2QualityLabels[window.quality] ?? 'Observation quality unavailable'
    : !view ? m2Error || 'Waiting for simulation state.'
      : m2StatusLabels[view.sample_status] || 'Rolling observations unavailable.';
  m2Text('m2RawStatus', status);
  m2Hidden('m2RawData', !data);
  if (!data) return;
  m2Text('m2RawCoverage', `${m2Value(window.observed_seconds)} of ${m2Value(window.window_seconds, 's')} observed · ${m2Value(data.packets, 'packets', 'Packet count missing')} · At T+${m2Value(view.raw.time, 's')}`);
  const rateMissing = window.quality === 'warming_up' ? 'Insufficient observations' : 'Missing';
  m2Text('m2PacketRate', m2Value(data.packets_per_second, 'packets/s', rateMissing));
  m2Text('m2ByteRate', m2Value(data.bytes_per_second, 'bytes/s', rateMissing));
  const packetMissing = data.packets === 0 ? 'Insufficient observations' : 'Missing';
  const timingMissing = Number.isFinite(data.packets) && data.packets < 2 ? 'Insufficient observations' : 'Missing';
  m2Metrics('m2RawMetrics', [
    ['Packet size mean', m2Value(data.packet_size_mean_bytes, 'B', packetMissing)],
    ['Minimum packet size', m2Value(data.packet_size_min_bytes, 'B', packetMissing)],
    ['Maximum packet size', m2Value(data.packet_size_max_bytes, 'B', packetMissing)],
    ['Packet size variance', m2Value(data.packet_size_variance_bytes2, 'B²', packetMissing)],
    ['Mean interarrival', m2Value(data.mean_interarrival_seconds, 's', timingMissing)],
    ['Interarrival variance', m2Value(data.interarrival_variance_seconds2, 's²', timingMissing)],
    ['Burstiness (CV)', m2Value(data.burstiness_cv, '', timingMissing)],
    [direction === 'outgoing' ? 'Destination concentration' : 'Source concentration',
      m2Value(data.peer_concentration, 'fraction', packetMissing)],
  ]);
  const concentration = $('m2RawMetrics').lastElementChild.firstElementChild;
  const label = direction === 'outgoing' ? 'Destination concentration' : 'Source concentration';
  if (concentration.textContent !== label) concentration.textContent = label;
}

function renderM2Baseline(sample) {
  const {baseline, quality, features} = sample;
  const missing = quality.missing_features?.length ?? features.filter(field => field.missing).length;
  const invalid = quality.invalid_features?.length ?? features.filter(field => field.invalid).length;
  const qualityNotes = [
    m2QualityLabels[quality.observation] || quality.observation,
    !quality.context_stable ? 'Context transition within window' : '',
    !quality.valid ? 'Comparison quality insufficient' : '',
    missing ? `${missing} missing features` : '',
    invalid ? `${invalid} invalid features` : '',
  ];
  m2Text('m2Quality', `Quality · ${qualityNotes.filter(Boolean).join(' · ')}`);
  const scope = baseline.scope;
  const source = scope ? `${scope} reference${scope === 'local' ? '' : ' (fallback)'} · ${baseline.sample_count} windows / ${baseline.distinct_vehicles} vehicles · age ${m2Value(baseline.age_seconds, 's')} at sampling`
    : m2ReferenceLabels[baseline.selection] || m2QualityLabels[baseline.selection] || 'Baseline unavailable';
  m2Text('m2Baseline', `Baseline · ${source}`);
  const context = sample.context || {};
  m2Text('m2ReferenceKey', [
    [context.region, context.rsu, context.density, context.mobility, context.category].filter(Boolean).join(' / '),
    baseline.version,
    scope && Array.isArray(baseline.key) ? `Reference key ${baseline.key.join(' / ')}` : '',
    scope ? `${baseline.context_coverage} contexts · updated at T+${m2Value(baseline.updated_at, 's')}` : '',
  ].filter(Boolean).join(' · '));
}

function renderM2Sample(view) {
  const sample = view?.sample;
  const structured = sample?.evidence_schema === 'marsnet.m2.evidence.v1';
  const status = sample ? (structured ? 'Structured evidence' : 'Preprocessed observations · Structured evidence disabled')
    : !view ? m2Error || 'Waiting for simulation state.'
      : m2StatusLabels[view.sample_status] || 'Medium-window evidence unavailable.';
  m2Text('m2SampleStatus', status);
  m2Hidden('m2SampleData', !sample);
  if (!sample) return;
  m2Text('m2SampleTiming', `T+${m2Value(sample.window_start)}–${m2Value(sample.window_end, 's')} · ${m2Value(sample.quality.observed_seconds)} of ${m2Value(sample.window_seconds, 's')} observed (${m2Value(sample.quality.coverage * 100, '%')}) · Sample age ${m2Value(view.sample_age_seconds, 's')}${structured ? ` · M2 at sampling ${sample.m2_state}` : ''}`);
  renderM2Baseline(sample);
  m2Hidden('m2StructuredReasons', !structured);
  if (structured) {
    const qualityCodes = Array.isArray(sample.reason_codes) ? sample.reason_codes.join(' · ') : '';
    const anomalyCodes = Array.isArray(sample.heuristic_codes) ? sample.heuristic_codes.join(' · ') : '';
    m2Text('m2QualityCodes', `Quality codes · ${qualityCodes || 'None reported'}`);
    m2Text('m2HeuristicCodes', `Anomaly codes · ${anomalyCodes || 'None reported'}`);
  }

  const featureSelect = $('m2Feature');
  const names = sample.features.map(feature => feature.name);
  if (Array.from(featureSelect.options, option => option.value).join() !== names.join()) {
    const selected = featureSelect.value;
    featureSelect.replaceChildren(...names.map(name => {
      const option = el('option', '', m2FeatureLabels[name] || name);
      option.value = name;
      return option;
    }));
    if (names.includes(selected)) featureSelect.value = selected;
  }
  const feature = sample.features.find(field => field.name === featureSelect.value) || sample.features[0];
  m2Metrics('m2FeatureMetrics', [
    ['Raw observation', m2Value(feature.raw, feature.unit, feature.invalid ? 'Invalid' : 'Missing')],
    ['Transformed value', m2Value(feature.preprocessed)],
    ['Standardized value (z)', m2Value(feature.standardized, '', 'Unavailable')],
    ['Robust bounded deviation', m2Value(feature.deviation, '', 'Unavailable')],
  ]);
  m2Text('m2FeatureQuality', [
    `Transform ${feature.scale}`,
    feature.invalid ? 'Invalid measurement' : feature.missing ? 'Missing measurement' : '',
    !feature.baseline_sample_sufficient ? 'Insufficient comparable baseline for this feature' : '',
  ].filter(Boolean).join(' · '));
  const stats = sample.reference_statistics?.[feature.name];
  m2Hidden('m2ReferenceDetails', !stats);
  if (stats && $('m2ReferenceDetails').open) m2Metrics('m2ReferenceMetrics', [
    ['Windows', m2Value(stats.count)], ['Vehicles', m2Value(stats.vehicles)],
    ['Mean', m2Value(stats.mean)], ['Standard deviation', m2Value(stats.std)],
    ['Variance', m2Value(stats.variance)],
    ['Median', m2Value(stats.median)], ['Median absolute deviation', m2Value(stats.mad)],
  ]);
}

function syncM2Options() {
  const collection = $(m2OptionInputs.collection);
  const preprocessing = $(m2OptionInputs.preprocessing);
  const evidence = $(m2OptionInputs.evidence);
  if (!collection.checked && preprocessing.checked) preprocessing.checked = false;
  if (!preprocessing.checked && evidence.checked) evidence.checked = false;
  const locked = m2Saving || !m2View;
  const save = $('m2SaveSettings');
  const unchanged = locked || !Object.entries(m2OptionInputs)
    .some(([key, id]) => $(id).checked !== m2View.settings.next_run[key]);
  for (const [node, disabled] of [
    [collection, locked],
    [preprocessing, locked || !collection.checked],
    [evidence, locked || !preprocessing.checked],
    [save, unchanged],
  ]) {
    if (node.disabled !== disabled) node.disabled = disabled;
  }
}

function renderM2() {
  if (!m2Visible()) return;
  const view = m2View;
  m2Text('m2Rsu', view?.context?.rsu ?? (view?.active ? 'Out of range' : '—'));
  m2Text('m2Region', view?.context?.region ?? (view?.active ? 'Unavailable' : '—'));
  m2Text('m2Mitigation', view?.m2_state ?? '—');
  const settings = view?.settings;
  if (settings && !m2Saving) {
    const nextKey = JSON.stringify(settings.next_run);
    if (nextKey !== m2SettingsKey) {
      m2SettingsKey = nextKey;
      for (const [key, id] of Object.entries(m2OptionInputs)) $(id).checked = settings.next_run[key];
    }
    const active = Object.keys(m2OptionInputs).filter(key => settings.active[key]);
    const pending = Object.keys(m2OptionInputs).some(key => settings.active[key] !== settings.next_run[key]);
    m2Text('m2ActiveSettings', `· ${active.length ? active.join(' + ') : 'disabled'}${pending ? ' · changes pending' : ''}`);
  } else if (!settings) m2Text('m2ActiveSettings', '');
  syncM2Options();
  renderM2Raw(view);
  renderM2Sample(view);
}

function initializeM2() {
  makeVehicleOptions($('m2Vehicle'));
  $('m2Vehicle').addEventListener('change', event => {
    selectedVehicle = event.currentTarget.value;
    selectedRsu = null;
    vehicleInspected = true;
    m2Invalidate();
  });
  for (const id of ['m2Window', 'm2Direction', 'm2Feature']) $(id).addEventListener('change', renderM2);
  $('m2ReferenceDetails').addEventListener('toggle', event => {
    if (event.currentTarget.open) renderM2();
  });
  $('m2SettingsForm').addEventListener('change', syncM2Options);
  $('m2SettingsForm').addEventListener('submit', async event => {
    event.preventDefault();
    if ($('m2SaveSettings').disabled) return;
    const settings = Object.fromEntries(Object.entries(m2OptionInputs).map(([key, id]) => [key, $(id).checked]));
    m2Saving = true;
    syncM2Options();
    try {
      const result = await requestJSON('/api/m2/settings', settings);
      m2Epoch++;
      if (m2View) m2View = {...m2View, settings: result};
      m2Text('m2SettingsMessage', 'Settings saved.');
    } catch (error) {
      m2Text('m2SettingsMessage', error.message);
    } finally {
      m2Saving = false;
      if (m2Visible()) renderM2();
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (currentTab === 'm2') m2Invalidate();
  });
}
