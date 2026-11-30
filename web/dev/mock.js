// DEV ONLY. Mock mode for checking the UI without the backend: open /index.html?mock=1
// Replaces window.fetch with canned responses shaped like docs/03-api-contract.md,
// using the sample data from docs/design-prototype. Nothing here is loaded without ?mock=1.

const clone = (x) => JSON.parse(JSON.stringify(x));
const now = () => new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
const band = (s) => (s >= 80 ? 'Very likely' : s >= 60 ? 'Likely' : s >= 40 ? 'Uncertain' : 'Unlikely');

const area = { id: 'a_hermanus', name: 'Hermanus, Western Cape', status: 'active', sources: 6, last_run_at: '2026-11-29T08:00:00Z' };

const trips = [
  { id: 't_8f2c', name: 'Weber · wine and birding', organizer: 'A. Planner',
    description: 'Retired couple from Germany, late 60s. Love wine and birding. Prefer a relaxed pace.',
    age_group: '60+', location_name: 'Hermanus, Western Cape', lat: -34.4187, lng: 19.2345, radius_km: 50,
    date_from: '2027-06-20', date_to: '2027-07-05', last_viewed_at: null, area, coverage: 'ready' },
  { id: 't_91aa', name: 'Miller family · first Cape trip', organizer: 'A. Planner',
    description: 'Family from the USA with two children under 5.', age_group: 'Family, young children',
    location_name: 'Hermanus, Western Cape', lat: -34.4187, lng: 19.2345, radius_km: 50,
    date_from: '2026-12-01', date_to: '2026-12-10', last_viewed_at: '2026-11-29T09:00:00Z', area, coverage: 'ready' },
  { id: 't_c3d0', name: 'Newlyweds · bush and adventure', organizer: 'A. Planner',
    description: 'Recently married couple, late 20s, adventurous, active.', age_group: 'Adults',
    location_name: 'Hoedspruit, Limpopo', lat: -24.35, lng: 30.95, radius_km: 60,
    date_from: '2027-08-14', date_to: '2027-08-21', last_viewed_at: null,
    area: { id: 'a_hoedspruit', name: 'Hoedspruit, Limpopo', status: 'pending', sources: 0, last_run_at: null }, coverage: 'pending' },
];

const sources = {
  s_fyn: { id: 's_fyn', name: 'hermanusfynarts.co.za', url: 'https://www.hermanusfynarts.co.za', page_url: 'https://www.hermanusfynarts.co.za/programme', kind: 'organiser', base: 88, quote: 'FynArts 2027 runs from 24 June to 4 July', read_at: '2026-11-29T08:01:00Z', verified_by: null, verified_at: null, score_breakdown: { authority: 40, freshness: 20, corroboration: 14, extraction: 14 } },
  s_whale: { id: 's_whale', name: 'whalecoast.info', url: 'https://whalecoast.info', page_url: 'https://whalecoast.info/whales', kind: 'official_tourism', base: 86, quote: 'Southern right whales visit Walker Bay from June to November', read_at: '2026-11-29T08:02:00Z', verified_by: null, verified_at: null, score_breakdown: { authority: 38, freshness: 18, corroboration: 16, extraction: 14 } },
  s_77: { id: 's_77', name: 'hermanuscountrymarket.co.za', url: 'https://hermanuscountrymarket.co.za', page_url: 'https://hermanuscountrymarket.co.za', kind: 'organiser', base: 90, quote: 'every Saturday from 9am to 2pm', read_at: '2026-11-29T08:01:00Z', verified_by: 'A. Planner', verified_at: '2026-11-28T10:00:00Z', score_breakdown: { authority: 40, freshness: 18, corroboration: 18, extraction: 14 } },
  s_agg: { id: 's_agg', name: 'allevents.in', url: 'https://allevents.in/hermanus/all', page_url: 'https://allevents.in/hermanus/all', kind: 'aggregator', base: 34, quote: 'Hermanus Country Market, Saturdays 8am – 12pm', read_at: '2026-11-15T07:00:00Z', verified_by: null, verified_at: null, score_breakdown: { authority: 5, freshness: 10, corroboration: 8, extraction: 11 } },
  s_pdf: { id: 's_pdf', name: 'Cape Whale Coast events PDF', url: 'https://whalecoast.info', page_url: 'https://whalecoast.info/events.pdf', kind: 'official_tourism', base: 78, quote: 'parkrun Hemel-en-Aarde, every Saturday 08:00', read_at: '2026-11-29T08:03:00Z', verified_by: null, verified_at: null, score_breakdown: { authority: 34, freshness: 18, corroboration: 12, extraction: 14 } },
  // Hostile data check: markup and a javascript: URL must render inert.
  s_evil: { id: 's_evil', name: '<img src=x onerror=alert(1)>evil.example', url: 'javascript:alert(1)', page_url: 'javascript:alert(2)', kind: 'aggregator', base: 20, quote: '<script>alert(3)</script> "quoted" & more', read_at: '2026-11-20T07:00:00Z', verified_by: null, verified_at: null, score_breakdown: { authority: 2, freshness: 8, corroboration: 4, extraction: 6 } },
};
function trustOf(s) { const score = s.verified_by ? Math.max(80, s.base) : s.base; return { score, band: band(score) }; }

const events = [
  { id: 'e_fyn', name: 'Hermanus FynArts Festival', summary: 'Ten days of music, exhibitions, talks and food and wine pairings across Hermanus.', category: 'arts', kind: 'one_off',
    start: '2027-06-24', end: '2027-07-04', start_time: null, date_precision: 'day', recurrence: null,
    venue: 'Various venues', town: 'Hermanus', distance_km: 0, location_precision: 'town',
    price: { type: 'paid', min: 150, max: 450, note: 'Per event; some free exhibitions', booking_url: 'https://www.hermanusfynarts.co.za/tickets' },
    event_status: 'active', conflict_note: null, srcs: ['s_fyn'], penalty: 0,
    trips: { t_8f2c: { rank: 1, rank_reason: 'Ten days of music, exhibitions and talks during their stay; suits a relaxed couple who enjoy culture and wine.', suitability: 'ok', status: 'new', change: null } } },
  { id: 'e_whale', name: 'Southern right whale season', summary: 'Whales calve in Walker Bay; visible from the cliff path.', category: 'nature', kind: 'season',
    start: '2027-06-01', end: '2027-11-30', start_time: null, date_precision: 'month', recurrence: null,
    venue: 'Walker Bay', town: 'Hermanus', distance_km: 0.4, location_precision: 'venue',
    price: { type: 'free', min: null, max: null, note: 'Shore-based viewing from the cliff path', booking_url: null },
    event_status: 'active', conflict_note: null, srcs: ['s_whale'], penalty: 0,
    trips: { t_8f2c: { rank: 2, rank_reason: 'Runs through their whole stay; a calm natural spectacle that fits their birding interest.', suitability: 'ok', status: 'seen', change: null },
             t_91aa: { rank: 1, rank_reason: 'Easy for small children from the cliff path.', suitability: 'ok', status: 'seen', change: null } } },
  { id: 'e_19ab', name: 'Hermanus Country Market', summary: 'Weekly market with local food, wine and crafts.', category: 'food_wine', kind: 'recurring',
    start: '2027-06-20', end: '2027-07-05', start_time: '09:00', date_precision: 'day', recurrence: 'every Saturday, 09:00 – 14:00',
    venue: 'Hermanus Cricket Club', town: 'Hermanus', distance_km: 1.2, location_precision: 'venue',
    price: { type: 'unknown', min: null, max: null, note: null, booking_url: null },
    event_status: 'active', conflict_note: "Opening hours differ: the organiser says 09:00 – 14:00; allevents.in says 08:00 – 12:00. The organiser's hours are kept because organisers take precedence over aggregators.",
    srcs: ['s_77', 's_agg', 's_evil'], penalty: 20,
    trips: { t_8f2c: { rank: 3, rank_reason: 'Relaxed Saturday market with local food and wine; matches their pace and love of wine.', suitability: 'ok', status: 'changed', change: 'start_time: 08:00 → 09:00' },
             t_91aa: { rank: 2, rank_reason: 'Short outing with food stalls; fine with small children.', suitability: 'ok', status: 'seen', change: null } } },
  { id: 'e_park', name: 'parkrun, Hemel-en-Aarde', summary: 'Free timed 5 km walk or run.', category: 'fitness', kind: 'recurring',
    start: '2027-06-20', end: '2027-07-05', start_time: '08:00', date_precision: 'day', recurrence: 'every Saturday, 08:00',
    venue: 'Hemel-en-Aarde Valley', town: 'Hermanus', distance_km: 5, location_precision: 'venue',
    price: { type: 'free', min: null, max: null, note: null, booking_url: null },
    event_status: 'active', conflict_note: null, srcs: ['s_pdf'], penalty: 0,
    trips: { t_8f2c: { rank: null, rank_reason: null, suitability: 'ok', status: 'new', change: null } } },
];

const changes = {
  e_19ab: [
    { changed_at: '2026-11-29T08:05:00Z', field: 'start_time', old: '08:00', new: '09:00', source_name: 'hermanuscountrymarket.co.za', agent: 'reviewer' },
    { changed_at: '2026-11-29T08:01:00Z', field: 'source', old: null, new: 'hermanuscountrymarket.co.za', source_name: 'hermanuscountrymarket.co.za', agent: 'finder' },
    { changed_at: '2026-11-16T09:00:00Z', field: 'status', old: 'unverified', new: 'active', source_name: null, agent: 'reviewer' },
    { changed_at: '2026-11-15T07:00:00Z', field: 'created', old: null, new: null, source_name: 'allevents.in', agent: 'finder' },
  ],
};

function eventView(e, tripId, full = true) {
  const srcs = e.srcs.map((id) => {
    const s = sources[id];
    const out = { id: s.id, name: s.name, url: s.url, page_url: s.page_url, kind: s.kind, trust: trustOf(s), quote: s.quote, read_at: s.read_at, verified_by: s.verified_by, verified_at: s.verified_at };
    if (!full) { delete out.quote; delete out.page_url; }
    return out;
  });
  const best = Math.max(...srcs.map((s) => s.trust.score));
  const score = Math.max(0, best - e.penalty);
  const out = { id: e.id, name: e.name, summary: e.summary, category: e.category, kind: e.kind, start: e.start, end: e.end,
    start_time: e.start_time, date_precision: e.date_precision, recurrence: e.recurrence, venue: e.venue, town: e.town,
    distance_km: e.distance_km, location_precision: e.location_precision, price: clone(e.price), confidence: { score, band: band(score) },
    event_status: e.event_status, conflict_note: e.conflict_note, trip: tripId && e.trips[tripId] ? clone(e.trips[tripId]) : null, sources: srcs };
  if (!full) delete out.summary;
  return out;
}

function tripSummary(t) {
  const evs = events.filter((e) => e.trips[t.id] && e.trips[t.id].status !== 'removed');
  return { ...clone(t), counts: { events: evs.length, new: evs.filter((e) => e.trips[t.id].status === 'new').length, changed: evs.filter((e) => e.trips[t.id].status === 'changed').length } };
}

// Simulated demo run: advances one tick per poll.
const runs = {};
function runView(r) {
  const t = r.tick;
  const phase = (from, to) => (t >= to ? 'done' : t >= from ? 'running' : 'pending');
  const log = ['finder  hermanusfynarts.co.za: page unchanged since last run, skipped', 'finder  whalecoast.info events PDF: 1 updated',
    'finder  hermanuscountrymarket.co.za: 1 updated (opening hours)', 'finder  quicket.co.za (Hermanus): 1 created, 1 rejected (outside_windows)',
    'finder  whalecoast.info weekly PDF: page unchanged, skipped', 'finder  allevents.in (Hermanus): 1 duplicate, attached as second source',
    'review  2 unverified events checked against their sources', 'review  1 conflict recorded (opening hours), 1 event activated',
    'match   4 events match this trip: 1 new, 1 changed', 'tailor  ranking 2 new or changed events', 'tailor  done. Run finished.'];
  return { run_id: r.run_id, trip_id: r.trip_id, area_id: 'a_hermanus', status: t >= 11 ? 'done' : 'running',
    steps: [
      { name: 'scout', status: 'skipped', done: 0, total: 0, note: 'Area already has 6 scored sources' },
      { name: 'finder', status: phase(0, 6), done: Math.min(t, 6), total: 6, note: 'searching only 20 Jun – 5 Jul 2027' },
      { name: 'reviewer', status: phase(6, 8), done: Math.max(0, Math.min(t - 6, 2)), total: 2, note: 'Checks unverified events, merges duplicates, records conflicts' },
      { name: 'matcher', status: phase(8, 9), done: 0, total: 0, note: 'Within 50 km of Hermanus and overlapping trip dates' },
      { name: 'tailor', status: phase(9, 11), done: Math.max(0, Math.min(t - 9, 2)), total: 2, note: 'Ranks only new or changed events' },
    ],
    counts: { events_created: t >= 4 ? 1 : 0, events_updated: t >= 3 ? 2 : t >= 2 ? 1 : 0, rejected: t >= 4 ? 1 : 0 },
    log: log.slice(0, t), cost_usd: Math.round(t * 0.004 * 1000) / 1000, started_at: r.started_at, finished_at: t >= 11 ? now() : null };
}

function err(status, error, fix) { return { status, body: { detail: { error, fix } } }; }

function handle(method, path, q, body) {
  let m;
  if (method === 'GET' && path === '/config') return { body: { demo: true } };
  if (method === 'GET' && path === '/trips') return { body: { trips: trips.map(tripSummary) } };
  if (method === 'POST' && path === '/trips') {
    if (!body || !body.name || !body.location_name || !body.date_from || !body.date_to) return err(422, 'name, location_name, date_from and date_to are required.', 'Send all four fields.');
    if (body.date_to < body.date_from) return err(422, 'date_to is before date_from.', 'Pick an end date on or after the start date.');
    if (/nowhere/i.test(body.location_name)) return err(422, `Could not geocode "${body.location_name}".`, 'Use a town and province, e.g. "Hermanus, Western Cape", or send lat and lng.');
    const hermanus = /hermanus/i.test(body.location_name);
    const t = { id: 't_' + Math.random().toString(16).slice(2, 6), organizer: '', description: '', age_group: 'Adults', radius_km: 50, ...body,
      lat: -34.4, lng: 19.2, last_viewed_at: null, area: hermanus ? area : { id: 'a_new', name: body.location_name, status: 'pending', sources: 0, last_run_at: null }, coverage: hermanus ? 'ready' : 'pending' };
    trips.unshift(t);
    return { status: 201, body: { trip: tripSummary(t), coverage: t.coverage } };
  }
  if ((m = path.match(/^\/trips\/([^/]+)\/events$/)) && method === 'GET') {
    const t = trips.find((x) => x.id === m[1]);
    if (!t) return err(404, `Trip ${m[1]} not found.`, 'Check the trip id; list trips with GET /trips.');
    const statuses = q.get('status') ? q.get('status').split(',') : null;
    const min = Number(q.get('min_confidence') || 0);
    const full = q.get('detail') !== 'concise';
    const list = events.filter((e) => e.trips[t.id])
      .map((e) => eventView(e, t.id, full))
      .filter((e) => (statuses ? statuses.includes(e.trip.status) : e.trip.status !== 'removed'))
      .filter((e) => e.confidence.score >= min)
      .sort((a, b) => (a.trip.rank ?? 1e9) - (b.trip.rank ?? 1e9) || a.start.localeCompare(b.start));
    return { body: { trip: tripSummary(t), events: list } };
  }
  if ((m = path.match(/^\/trips\/([^/]+)\/viewed$/)) && method === 'POST') {
    const t = trips.find((x) => x.id === m[1]);
    if (!t) return err(404, `Trip ${m[1]} not found.`, 'Check the trip id.');
    events.forEach((e) => { const te = e.trips[t.id]; if (te && (te.status === 'new' || te.status === 'changed')) { te.status = 'seen'; te.change = null; } });
    t.last_viewed_at = now();
    return { body: { trip_id: t.id, last_viewed_at: t.last_viewed_at } };
  }
  if ((m = path.match(/^\/events\/([^/]+)$/)) && method === 'GET') {
    const e = events.find((x) => x.id === m[1]);
    if (!e) return err(404, `Event ${m[1]} not found.`, 'Check the event id.');
    const ev = eventView(e, q.get('trip'), true);
    ev.sources.forEach((s) => { s.score_breakdown = clone(sources[s.id].score_breakdown); });
    return { body: { event: ev, changes: clone(changes[e.id] || [{ changed_at: e.srcs.map((id) => sources[id].read_at).sort()[0], field: 'created', old: null, new: null, source_name: sources[e.srcs[0]].name, agent: 'finder' }]) } };
  }
  if ((m = path.match(/^\/sources\/([^/]+)\/verify$/))) {
    const s = sources[m[1]];
    if (!s) return err(404, `Source ${m[1]} not found.`, 'Check the source id.');
    if (method === 'POST') {
      if (!body || !body.verified_by) return err(422, 'verified_by is required.', 'Send {"verified_by": "<your name>"}.');
      s.verified_by = body.verified_by; s.verified_at = now();
    } else if (method === 'DELETE') { s.verified_by = null; s.verified_at = null; }
    return { body: { source: { id: s.id, name: s.name, url: s.url, kind: s.kind, trust: trustOf(s), verified_by: s.verified_by, verified_at: s.verified_at } } };
  }
  if ((m = path.match(/^\/trips\/([^/]+)\/refresh$/)) && method === 'POST') {
    const existing = Object.values(runs).find((r) => r.trip_id === m[1] && r.tick < 11);
    if (existing) return { status: 202, body: { run_id: existing.run_id } };
    const run_id = 'r_' + Date.now();
    runs[run_id] = { run_id, trip_id: m[1], tick: 0, started_at: now() };
    return { status: 202, body: { run_id } };
  }
  if ((m = path.match(/^\/pipeline-runs\/([^/]+)$/)) && method === 'GET') {
    const r = runs[m[1]];
    if (!r) return err(404, `Run ${m[1]} not found.`, 'Start a run with POST /trips/{id}/refresh.');
    const out = runView(r);
    r.tick = Math.min(11, r.tick + 1);
    return { body: out };
  }
  return err(404, `No mock for ${method} ${path}.`, 'Add it to web/dev/mock.js.');
}

export function installMock() {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === 'string' ? input : input.url, location.href);
    if (url.origin !== location.origin) return realFetch(input, init);
    const method = (init.method || 'GET').toUpperCase();
    let body = null;
    if (init.body) { try { body = JSON.parse(init.body); } catch (e) { body = null; } }
    await new Promise((r) => setTimeout(r, 250)); // let loading states show
    const res = handle(method, url.pathname, url.searchParams, body);
    console.debug('[mock]', method, url.pathname + url.search, res.status || 200);
    return new Response(JSON.stringify(res.body), { status: res.status || 200, headers: { 'Content-Type': 'application/json' } });
  };
}
