// Event Feed planner UI. Vanilla ES module, no build step.
// Built against docs/03-api-contract.md. All API text is escaped by the html`` tag below.

// ---------------------------------------------------------------------------
// Optional mock mode (?mock=1): swaps fetch for canned contract-shaped responses.
// Kept in web/dev/ so it is clearly separate from the real app.
// ---------------------------------------------------------------------------
const MOCK = new URLSearchParams(location.search).has('mock');
if (MOCK) {
  const m = await import('./dev/mock.js');
  m.installMock();
}

// ---------------------------------------------------------------------------
// Escaping and templating
// ---------------------------------------------------------------------------
class Raw { constructor(s) { this.s = s; } toString() { return this.s; } }
const raw = (s) => new Raw(String(s));
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
function esc(v) { return String(v ?? '').replace(/[&<>"']/g, (c) => ESC[c]); }
function fmtVal(v) {
  if (v instanceof Raw) return v.s;
  if (Array.isArray(v)) return v.map(fmtVal).join('');
  if (v === null || v === undefined || v === false) return '';
  return esc(v);
}
// Tagged template: every ${value} is escaped unless it is itself html`` output (Raw).
function html(strings, ...vals) {
  let out = '';
  strings.forEach((s, i) => { out += s; if (i < vals.length) out += fmtVal(vals[i]); });
  return new Raw(out);
}
// Only http(s) links from scraped data are allowed; anything else renders as plain text.
function safeUrl(u) {
  if (!u || typeof u !== 'string') return '';
  try {
    const url = new URL(String(u || ''), location.href);
    return (url.protocol === 'http:' || url.protocol === 'https:') ? url.href : '';
  } catch (e) { return ''; }
}
function extLink(url, text, cls = '') {
  const href = safeUrl(url);
  if (!href) return html`<span class="${cls}">${text}</span>`;
  return html`<a class="${cls}" href="${href}" target="_blank" rel="noopener noreferrer">${text}</a>`;
}

// ---------------------------------------------------------------------------
// Storage helpers (all wrapped: storage can be unavailable)
// ---------------------------------------------------------------------------
function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } }
function ssGet(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } }
function ssSet(k, v) { try { sessionStorage.setItem(k, v); } catch (e) { /* ignore */ } }

// Trip summaries seen this session, so the event detail and run screens can show trip name and dates.
function cacheTrip(t) {
  if (!t || !t.id) return;
  let all = {};
  try { all = JSON.parse(ssGet('ef-trips') || '{}') || {}; } catch (e) { all = {}; }
  all[t.id] = t;
  ssSet('ef-trips', JSON.stringify(all));
}
function cachedTrip(id) {
  try { return (JSON.parse(ssGet('ef-trips') || '{}') || {})[id] || null; } catch (e) { return null; }
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------
class ApiError extends Error {
  constructor(status, error, fix) { super(error); this.status = status; this.error = error; this.fix = fix || ''; }
}
async function api(path, { method = 'GET', body } = {}) {
  const opts = { method, headers: { Accept: 'application/json' } };
  if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  let res;
  try { res = await fetch(path, opts); } catch (e) {
    throw new ApiError(0, 'Could not reach the Event Feed server.', 'Check that the server is running, then try again.');
  }
  const text = await res.text();
  let data = null;
  if (text) { try { data = JSON.parse(text); } catch (e) { data = null; } }
  if (!res.ok) {
    const d = data && data.detail;
    let error = '';
    let fix = '';
    if (d && typeof d === 'object' && !Array.isArray(d)) { error = d.error || ''; fix = d.fix || ''; }
    else if (Array.isArray(d)) {
      // FastAPI's own validation errors (422) arrive as a list, not the contract's {error, fix}.
      error = d.map((x) => [(x.loc || []).filter((p) => p !== 'body').join('.'), x.msg].filter(Boolean).join(': ')).join('; ');
      fix = 'Correct the highlighted fields and try again.';
    } else if (typeof d === 'string') error = d;
    throw new ApiError(res.status, error || `The server returned an error (${res.status}).`, fix);
  }
  return data;
}
let configPromise = null;
function getConfig() {
  if (!configPromise) configPromise = api('/config').then((c) => c || { demo: false }).catch(() => ({ demo: false }));
  return configPromise;
}
const enc = encodeURIComponent;

// ---------------------------------------------------------------------------
// Formatting
// ---------------------------------------------------------------------------
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || '');
  return m ? { y: +m[1], m: +m[2], d: +m[3] } : null;
}
function fmtDate(s) { const p = parseDate(s); return p ? `${p.d} ${MONTHS[p.m - 1]} ${p.y}` : (s || ''); }
function fmtRange(a, b, precision = 'day') {
  const p = parseDate(a);
  const q = parseDate(b) || p;
  if (!p) return a || '';
  if (precision === 'year') return p.y === q.y ? `${p.y}` : `${p.y} – ${q.y}`;
  if (precision === 'month') {
    if (p.y === q.y && p.m === q.m) return `${MONTHS_LONG[p.m - 1]} ${p.y}`;
    if (p.y === q.y) return `${MONTHS_LONG[p.m - 1]} – ${MONTHS_LONG[q.m - 1]} ${p.y}`;
    return `${MONTHS_LONG[p.m - 1]} ${p.y} – ${MONTHS_LONG[q.m - 1]} ${q.y}`;
  }
  if (p.y === q.y && p.m === q.m && p.d === q.d) return fmtDate(a);
  if (p.y === q.y && p.m === q.m) return `${p.d} – ${q.d} ${MONTHS[p.m - 1]} ${p.y}`;
  if (p.y === q.y) return `${p.d} ${MONTHS[p.m - 1]} – ${q.d} ${MONTHS[q.m - 1]} ${p.y}`;
  return `${fmtDate(a)} – ${fmtDate(b)}`;
}
// Timestamps are UTC; show the date in SAST (UTC+2, no daylight saving).
function fmtTs(ts) {
  const d = new Date(ts);
  if (!ts || isNaN(d)) return ts || '';
  const s = new Date(d.getTime() + 2 * 3600 * 1000);
  return `${s.getUTCDate()} ${MONTHS[s.getUTCMonth()]} ${s.getUTCFullYear()}`;
}
function cap(s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); }
function humanize(s) { return cap(String(s || '').replace(/_/g, ' ')); }
function plural(n, one, many) { return `${n} ${n === 1 ? one : many}`; }
function fmtKm(km) {
  if (km === null || km === undefined || km === '') return '';
  const n = Number(km);
  if (!isFinite(n)) return '';
  return `${n < 10 ? Math.round(n * 10) / 10 : Math.round(n)} km`;
}
function fmtMoney(n) { return 'R' + Number(n).toLocaleString('en-ZA', { maximumFractionDigits: 2 }); }

const CATEGORY = { festival: 'Festival', sport: 'Sport', food_wine: 'Food and wine', arts: 'Arts', nature: 'Nature', fitness: 'Fitness' };
const categoryLabel = (c) => CATEGORY[c] || humanize(c);
const AGENT = { scout: 'Source Scout', finder: 'Event Finder', reviewer: 'Event Reviewer', matcher: 'Trip Matcher', tailor: 'Trip Tailor', planner: 'Planner' };
const agentLabel = (a) => AGENT[a] || humanize(a);
const STEP_LABEL = { scout: 'Source Scout', finder: 'Event Finder', reviewer: 'Event Reviewer', matcher: 'Trip Matcher', tailor: 'Trip Tailor' };

const BAND_CLASS = { 'Very likely': 't-vl', Likely: 't-l', Uncertain: 't-u', Unlikely: 't-ul' };
function bandFromScore(s) { return s >= 80 ? 'Very likely' : s >= 60 ? 'Likely' : s >= 40 ? 'Uncertain' : 'Unlikely'; }
function bandClass(c) { const band = (c && c.band) || bandFromScore(c && c.score); return BAND_CLASS[band] || 't-quiet'; }
function bandName(c) { return (c && c.band) || bandFromScore(c && c.score); }

const STATUS = { new: ['New', 't-new'], changed: ['Changed', 't-chg'], removed: ['Removed', 't-ul'] };
function statusBadge(status) {
  const s = STATUS[status];
  return s ? html`<span class="badge ${s[1]}">${s[0]}</span>` : '';
}

function priceText(p) {
  if (!p || !p.type || p.type === 'unknown') return 'Unknown (not stated by the source)';
  if (p.type === 'free') return 'Free';
  let t = 'Paid';
  const hasMin = p.min !== null && p.min !== undefined;
  const hasMax = p.max !== null && p.max !== undefined;
  if (hasMin && hasMax) t += ' · ' + (Number(p.min) === Number(p.max) ? fmtMoney(p.min) : `${fmtMoney(p.min)}–${fmtMoney(p.max)}`);
  else if (hasMin) t += ` · from ${fmtMoney(p.min)}`;
  else if (hasMax) t += ` · up to ${fmtMoney(p.max)}`;
  return t;
}
function whenText(ev) {
  if (ev.recurrence) return cap(ev.recurrence);
  let t = fmtRange(ev.start, ev.end, ev.date_precision);
  if (ev.start_time) t += ` · ${ev.start_time}`;
  return t;
}
// Plain date arithmetic on what the API gives us: which part of the stay the event overlaps.
function duringText(ev, trip) {
  if (!trip || !trip.date_from || !trip.date_to || !ev.start) return '';
  const evEnd = ev.end || ev.start;
  const from = ev.start > trip.date_from ? ev.start : trip.date_from;
  const to = evEnd < trip.date_to ? evEnd : trip.date_to;
  if (from > to) return '';
  const whole = from === trip.date_from && to === trip.date_to;
  if (ev.kind === 'recurring') return whole ? 'Repeats throughout your stay' : `Repeats ${fmtRange(from, to)}`;
  if (whole) return 'Your whole stay';
  return `During your stay: ${fmtRange(from, to)}`;
}
function locParts(name) {
  const s = String(name || '');
  const i = s.indexOf(',');
  return i < 0 ? html`<strong>${s}</strong>` : html`<strong>${s.slice(0, i)}</strong>${s.slice(i)}`;
}
function townOf(name) { return String(name || '').split(',')[0].trim(); }

// ---------------------------------------------------------------------------
// Icons (copied from the prototype)
// ---------------------------------------------------------------------------
const ICON = {
  back: raw('<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3L5 8l5 5" stroke="currentColor" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"></path></svg>'),
  refresh: raw('<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M13 8a5 5 0 1 1-1.5-3.6M13 2.5v3h-3" stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"></path></svg>'),
  moon: raw('<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M15 10.6A6.5 6.5 0 0 1 7.4 3a6.5 6.5 0 1 0 7.6 7.6z" stroke="currentColor" stroke-width="1.6" fill="none" stroke-linejoin="round"></path></svg>'),
  sun: raw('<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="3.4" stroke="currentColor" stroke-width="1.6" fill="none"></circle><path d="M9 1.5v2M9 14.5v2M1.5 9h2M14.5 9h2M3.7 3.7l1.4 1.4M12.9 12.9l1.4 1.4M3.7 14.3l1.4-1.4M12.9 5.1l1.4-1.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"></path></svg>'),
  clock: raw('<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="7.5" stroke="#7A4A00" stroke-width="1.5" fill="none"></circle><path d="M9 5v4.5l3 1.8" stroke="#7A4A00" stroke-width="1.5" fill="none" stroke-linecap="round"></path></svg>'),
  checkSm: raw('<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 7.2l2.6 2.6L11 4.4" stroke="#14532D" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"></path></svg>'),
  check: raw('<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.2l3 3L12.5 5" stroke="#14532D" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"></path></svg>'),
  warn: raw('<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2.5l8 14H2l8-14z" stroke="#8A4B08" stroke-width="1.6" fill="none" stroke-linejoin="round"></path><path d="M10 8v4M10 14.5v.5" stroke="#8A4B08" stroke-width="1.6" stroke-linecap="round"></path></svg>'),
  stepDone: raw('<svg width="22" height="22" viewBox="0 0 22 22"><circle cx="11" cy="11" r="10" fill="#1E6B47"></circle><path d="M6.5 11.3l3 3 6-6" stroke="#FFFFFF" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"></path></svg>'),
  stepRunning: raw('<svg width="22" height="22" viewBox="0 0 22 22"><circle cx="11" cy="11" r="9" stroke="#1D4F91" stroke-width="2" fill="none"></circle><circle cx="11" cy="11" r="4" fill="#1D4F91"></circle></svg>'),
  stepPending: raw('<svg width="22" height="22" viewBox="0 0 22 22"><circle cx="11" cy="11" r="9" stroke="#B9C0B4" stroke-width="2" fill="none"></circle></svg>'),
  stepSkipped: raw('<svg width="22" height="22" viewBox="0 0 22 22"><circle cx="11" cy="11" r="9" stroke="#55605A" stroke-width="2" fill="none"></circle><path d="M7 11h8" stroke="#55605A" stroke-width="2" stroke-linecap="round"></path></svg>'),
  // Not in the prototype: failed step, drawn in the same style with the "Unlikely" red.
  stepFailed: raw('<svg width="22" height="22" viewBox="0 0 22 22"><circle cx="11" cy="11" r="9" stroke="#7F1D1D" stroke-width="2" fill="none"></circle><path d="M8 8l6 6M14 8l-6 6" stroke="#7F1D1D" stroke-width="2" stroke-linecap="round"></path></svg>'),
};

// ---------------------------------------------------------------------------
// Theme
// ---------------------------------------------------------------------------
const themeBtn = document.getElementById('theme-toggle');
function isDark() { return document.documentElement.classList.contains('theme-dark'); }
function paintThemeButton() {
  const label = isDark() ? 'Switch to light mode' : 'Switch to dark mode';
  themeBtn.setAttribute('aria-label', label);
  themeBtn.title = label;
  themeBtn.innerHTML = String(isDark() ? ICON.sun : ICON.moon);
}
themeBtn.addEventListener('click', () => {
  const dark = !isDark();
  lsSet('ef-theme', dark ? 'dark' : 'light');
  document.documentElement.className = dark ? 'theme-dark' : 'theme-light';
  paintThemeButton();
});
paintThemeButton();

// ---------------------------------------------------------------------------
// Router and view lifecycle
// ---------------------------------------------------------------------------
const main = document.getElementById('main');
const navEl = document.getElementById('nav');
const modePill = document.getElementById('mode-pill');

function parseRoute() {
  const h = location.hash.replace(/^#/, '') || '/trips';
  const qi = h.indexOf('?');
  const path = qi < 0 ? h : h.slice(0, qi);
  const q = new URLSearchParams(qi < 0 ? '' : h.slice(qi + 1));
  let seg;
  try { seg = path.split('/').filter(Boolean).map(decodeURIComponent); } catch (e) { return { name: 'notfound' }; }
  if (seg[0] === 'trips' && seg.length === 1) return { name: 'trips' };
  if (seg[0] === 'trips' && seg.length === 2) return { name: 'trip', tripId: seg[1] };
  if (seg[0] === 'trips' && seg.length === 3 && seg[2] === 'run') return { name: 'run', tripId: seg[1] };
  if (seg[0] === 'events' && seg.length === 2) return { name: 'event', eventId: seg[1], tripId: q.get('trip') || null };
  return { name: 'notfound' };
}
const href = {
  trips: () => '#/trips',
  trip: (id) => `#/trips/${enc(id)}`,
  run: (id) => `#/trips/${enc(id)}/run`,
  event: (id, tripId) => `#/events/${enc(id)}` + (tripId ? `?trip=${enc(tripId)}` : ''),
};

// Each navigation gets a fresh view object; async work checks view.alive before touching the DOM.
let view = { alive: false };
function newView(route) {
  view.alive = false;
  if (view.timer) clearTimeout(view.timer);
  view = { alive: true, route, actions: {}, timer: null };
  return view;
}

function renderNav(route, demo) {
  const items = [{ label: 'Trips', href: href.trips(), current: route.name === 'trips' }];
  if (route.tripId) {
    items.push({ label: 'Trip events', href: href.trip(route.tripId), current: route.name === 'trip' });
  }
  if (route.name === 'event') items.push({ label: 'Event detail', href: location.hash, current: true });
  if (route.tripId && (demo || route.name === 'run')) {
    items.push({ label: 'Pipeline run (demo)', href: href.run(route.tripId), current: route.name === 'run' });
  }
  navEl.innerHTML = String(html`${items.map((i) => html`<a href="${i.href}"${i.current ? raw(' aria-current="page"') : ''}>${i.label}</a>`)}`);
  const pill = MOCK ? 'Mock data' : demo ? 'Demo mode' : '';
  modePill.hidden = !pill;
  modePill.textContent = pill;
}

const TITLES = { trips: 'Trips', trip: 'Trip events', event: 'Event detail', run: 'Pipeline run (demo)', notfound: 'Not found' };

async function route() {
  const r = parseRoute();
  const v = newView(r);
  document.title = `${TITLES[r.name]} · Event Feed`;
  renderNav(r, false);
  main.innerHTML = String(loadingBlock('Loading…'));
  const cfg = await getConfig();
  if (!v.alive) return;
  v.demo = !!cfg.demo;
  renderNav(r, v.demo);
  if (r.name === 'trips') return screenTrips(v);
  if (r.name === 'trip') return screenTripEvents(v);
  if (r.name === 'event') return screenEvent(v);
  if (r.name === 'run') return screenRun(v);
  main.innerHTML = String(html`<div class="page">${errorBlock(new ApiError(404, 'This page does not exist.', 'Go back to the list of trips.'), html`<a class="btn btn-primary" href="${href.trips()}">All trips</a>`)}</div>`);
}

let firstRoute = true;
window.addEventListener('hashchange', () => { route().then(focusMain); });
function focusMain() { if (!firstRoute) main.focus({ preventScroll: false }); firstRoute = false; window.scrollTo(0, 0); }

// Delegated events: elements carry data-action="name"; the current view registers handlers.
main.addEventListener('click', (e) => {
  const el = e.target.closest('[data-action]');
  if (!el || !main.contains(el) || el.tagName === 'FORM') return;
  const fn = view.actions[el.dataset.action];
  if (fn) { e.preventDefault(); fn(el, e); }
});
main.addEventListener('submit', (e) => {
  const form = e.target.closest('form[data-action]');
  if (!form) return;
  e.preventDefault();
  const fn = view.actions[form.dataset.action];
  if (fn) fn(form, e);
});

// Shared blocks
function loadingBlock(text) { return html`<div class="state" role="status" aria-live="polite">${text}</div>`; }
function errorBlock(err, extra) {
  return html`<div class="state error" role="alert"><strong>${err.error || err.message || 'Something went wrong.'}</strong>${err.fix ? html`<div>${err.fix}</div>` : ''}${extra || ''}</div>`;
}
function errorNotice(err) {
  return html`<div class="notice notice-error" role="alert"><strong>${err.error || err.message || 'Something went wrong.'}</strong>${err.fix ? err.fix : ''}</div>`;
}
function setHTML(sel, content) { const el = main.querySelector(sel); if (el) el.innerHTML = String(content); return el; }
function backLink(to, text) { return html`<a class="back-link" href="${to}">${ICON.back}${text}</a>`; }

// ---------------------------------------------------------------------------
// Screen: Trips
// ---------------------------------------------------------------------------
const AGE_GROUPS = ['Adults', 'Family, young children', 'Family, teenagers', '60+'];

function screenTrips(v) {
  const organizer = lsGet('ef-planner') || '';
  main.innerHTML = String(html`
<div class="page page-trips">
  <div class="page-head">
    <div>
      <h1>Trips</h1>
      <p>Verified events on during each trip, ranked for the traveller.</p>
    </div>
    <p class="summary muted" id="trips-summary"></p>
  </div>
  <div class="cols">
    <section class="col-main" aria-label="Your trips" id="trip-list" aria-busy="true">${loadingBlock('Loading trips…')}</section>
    <aside class="col-side card new-trip" aria-label="New trip">
      <h2>New trip</h2>
      <p class="intro">One location per trip. Events are matched by distance and dates.</p>
      <form class="form" data-action="createTrip" novalidate>
        <div class="field"><label for="nt-name">Trip name</label>
          <input id="nt-name" name="name" type="text" required autocomplete="off" placeholder="e.g. Weber · wine and birding"></div>
        <div class="field"><label for="nt-org">Organizer</label>
          <input id="nt-org" name="organizer" type="text" autocomplete="name" placeholder="e.g. A. Planner" value="${organizer}"></div>
        <div class="field"><label for="nt-loc">Location</label>
          <input id="nt-loc" name="location_name" type="text" required placeholder="e.g. Hermanus, Western Cape"></div>
        <div class="grid-3">
          <div class="field"><label for="nt-radius">Radius (km)</label>
            <input id="nt-radius" name="radius_km" type="number" min="1" step="1" inputmode="numeric" value="50"></div>
          <div class="field"><label for="nt-from">From</label>
            <input id="nt-from" name="date_from" type="date" required></div>
          <div class="field"><label for="nt-to">To</label>
            <input id="nt-to" name="date_to" type="date" required></div>
        </div>
        <div class="field"><label for="nt-desc">Traveller description</label>
          <textarea id="nt-desc" name="description" rows="3" placeholder="Who is travelling and what they enjoy" aria-describedby="nt-desc-hint"></textarea>
          <span class="hint" id="nt-desc-hint">Used only to rank events. Never sent in web searches.</span></div>
        <div class="field"><label for="nt-age">Age group</label>
          <select id="nt-age" name="age_group">${AGE_GROUPS.map((a) => html`<option value="${a}">${a}</option>`)}</select></div>
        <div id="nt-msg" aria-live="polite"></div>
        <button type="submit" class="btn btn-primary submit" id="nt-submit">Create trip</button>
        <p class="foot">If an existing area covers this trip, matching events appear straight away. Otherwise a new area is scouted first, which can take a while.</p>
      </form>
    </aside>
  </div>
</div>`);

  v.actions.reloadTrips = () => loadTrips(v);
  v.actions.createTrip = (form) => createTrip(v, form);
  loadTrips(v);
}

async function loadTrips(v) {
  const list = main.querySelector('#trip-list');
  list.setAttribute('aria-busy', 'true');
  setHTML('#trip-list', loadingBlock('Loading trips…'));
  try {
    const data = await api('/trips');
    if (!v.alive) return;
    const trips = (data && data.trips) || [];
    trips.forEach(cacheTrip);
    const withNews = trips.filter((t) => t.counts && (t.counts.new || t.counts.changed)).length;
    setHTML('#trips-summary', trips.length ? `${plural(trips.length, 'trip', 'trips')} · ${withNews} with new or changed events` : '');
    setHTML('#trip-list', trips.length
      ? html`${trips.map((t) => tripCard(t, v.demo))}`
      : html`<div class="state">No trips yet. Create the first one with the New trip form.</div>`);
  } catch (err) {
    if (!v.alive) return;
    setHTML('#trip-list', errorBlock(err, html`<button type="button" class="btn btn-secondary" data-action="reloadTrips">Try again</button>`));
  } finally {
    if (v.alive) list.setAttribute('aria-busy', 'false');
  }
}

function tripCard(t, demo) {
  const counts = t.counts || {};
  const pending = t.coverage === 'pending';
  const hasNews = counts.new || counts.changed;
  const area = t.area || {};
  return html`
<article class="card trip-card${pending ? ' pending' : ''}">
  <div class="row-between">
    <div>
      <h2>${t.name}</h2>
      ${t.description ? html`<p class="desc">${t.description}</p>` : ''}
    </div>
    ${pending ? html`<span class="pill t-u">Coverage pending</span>` : html`<span class="pill t-vl">Coverage ready</span>`}
  </div>
  <div class="meta">
    <span>${locParts(t.location_name)} · ${fmtKm(t.radius_km)}</span>
    <span>${fmtRange(t.date_from, t.date_to)}</span>
    ${t.age_group ? html`<span class="muted">Age group ${t.age_group}</span>` : ''}
    ${t.organizer ? html`<span class="muted">Organizer ${t.organizer}</span>` : ''}
  </div>
  ${pending ? html`
  <div class="callout callout-pending">${ICON.clock}
    <span>New area: ${area.sources ? `${plural(area.sources, 'source', 'sources')} found so far` : 'no sources yet'} for ${townOf(t.location_name)}. The Source Scout is finding and scoring sources; events appear here as <strong>new</strong> when the first collection finishes.</span>
  </div>` : ''}
  <div class="trip-foot${pending && !counts.events ? ' end' : ''}">
    ${!pending || counts.events ? html`
    <div class="pills">
      <span class="pill sm t-neutral">${plural(counts.events || 0, 'event', 'events')}</span>
      ${counts.new ? html`<span class="pill sm t-new">${counts.new} new</span>` : ''}
      ${counts.changed ? html`<span class="pill sm t-chg">${counts.changed} changed</span>` : ''}
      ${!hasNews ? html`<span class="pill sm t-quiet">No changes since last visit</span>` : ''}
    </div>` : ''}
    <div class="pills">
      ${pending && demo ? html`<a class="btn btn-outline btn-wide" href="${href.run(t.id)}">View run progress</a>` : ''}
      ${!pending || counts.events || !demo ? html`<a class="btn ${hasNews ? 'btn-primary' : 'btn-outline'} btn-wide" href="${href.trip(t.id)}">Open events<span class="sr-only"> for ${t.name}</span></a>` : ''}
    </div>
  </div>
</article>`;
}

async function createTrip(v, form) {
  const msg = main.querySelector('#nt-msg');
  const btn = main.querySelector('#nt-submit');
  const fd = new FormData(form);
  const val = (k) => String(fd.get(k) || '').trim();
  // Light client-side checks; the server remains the authority.
  const missing = [['name', 'Trip name'], ['location_name', 'Location'], ['date_from', 'From'], ['date_to', 'To']].filter(([k]) => !val(k)).map(([, l]) => l);
  if (missing.length) {
    msg.innerHTML = String(errorNotice({ error: `Missing: ${missing.join(', ')}.`, fix: 'Fill in these fields and try again.' }));
    form.querySelectorAll('[required]').forEach((el) => el.setAttribute('aria-invalid', el.value.trim() ? 'false' : 'true'));
    form.querySelector('[aria-invalid="true"]')?.focus();
    return;
  }
  form.querySelectorAll('[aria-invalid]').forEach((el) => el.removeAttribute('aria-invalid'));
  const body = {
    name: val('name'),
    location_name: val('location_name'),
    radius_km: val('radius_km') ? Number(val('radius_km')) : 50,
    date_from: val('date_from'),
    date_to: val('date_to'),
    age_group: val('age_group'),
  };
  if (val('organizer')) { body.organizer = val('organizer'); lsSet('ef-planner', body.organizer); }
  if (val('description')) body.description = val('description');

  btn.disabled = true;
  btn.textContent = 'Creating trip…';
  msg.innerHTML = '';
  try {
    const res = await api('/trips', { method: 'POST', body });
    if (!v.alive) return;
    const trip = res && res.trip;
    cacheTrip(trip);
    form.reset();
    form.querySelector('#nt-org').value = lsGet('ef-planner') || '';
    const pending = (res && res.coverage) === 'pending';
    msg.innerHTML = String(html`<div class="notice notice-ok" role="status">
      ${pending ? 'Trip created. This is a new area, so its sources are scouted first; events appear when the first collection finishes.' : 'Trip created. Matching events are ready.'}
      ${trip && trip.id ? html` <a href="${href.trip(trip.id)}">Open events</a>` : ''}</div>`);
    loadTrips(v);
  } catch (err) {
    if (!v.alive) return;
    msg.innerHTML = String(errorNotice(err));
  } finally {
    if (v.alive) { btn.disabled = false; btn.textContent = 'Create trip'; }
  }
}

// ---------------------------------------------------------------------------
// Screen: Trip events
// ---------------------------------------------------------------------------
function screenTripEvents(v) {
  v.filter = 'all';
  v.veryLikely = false;
  v.trip = null;
  main.innerHTML = String(html`
<div class="page">
  ${backLink(href.trips(), 'All trips')}
  <div id="trip-head">${loadingBlock('Loading trip events…')}</div>
  <div id="trip-notice" aria-live="polite"></div>
  <div id="trip-toolbar"></div>
  <div id="trip-events" aria-live="polite"></div>
</div>`);

  v.actions.filter = (el) => { v.filter = el.dataset.value; loadTripEvents(v); };
  v.actions.veryLikely = () => { v.veryLikely = !v.veryLikely; loadTripEvents(v); };
  v.actions.reloadEvents = () => loadTripEvents(v);
  v.actions.markViewed = (el) => markViewed(v, el);
  loadTripEvents(v);
}

async function loadTripEvents(v) {
  const tripId = v.route.tripId;
  const q = new URLSearchParams();
  if (v.filter === 'new' || v.filter === 'changed') q.set('status', v.filter);
  if (v.veryLikely) q.set('min_confidence', '80');
  const qs = q.toString();
  if (v.trip) {
    renderToolbar(v, null, true);
    setHTML('#trip-events', loadingBlock('Loading events…'));
  }
  try {
    const data = await api(`/trips/${enc(tripId)}/events${qs ? '?' + qs : ''}`);
    if (!v.alive) return;
    v.trip = data.trip;
    cacheTrip(data.trip);
    document.title = `${data.trip.name} · Event Feed`;
    renderTripHead(v);
    renderToolbar(v, data.events || [], false);
    renderEventList(v, data.events || []);
  } catch (err) {
    if (!v.alive) return;
    const retry = html`<button type="button" class="btn btn-secondary" data-action="reloadEvents">Try again</button>`;
    if (!v.trip) { setHTML('#trip-head', errorBlock(err, retry)); return; }
    renderToolbar(v, [], false);
    setHTML('#trip-events', errorBlock(err, retry));
  }
}

function renderTripHead(v) {
  const t = v.trip;
  const area = t.area || {};
  const pending = t.coverage === 'pending';
  setHTML('#trip-head', html`
<section class="card trip-summary" aria-label="Trip summary">
  <div class="main">
    <h1>${t.name}</h1>
    ${t.description ? html`<p class="desc">${t.description}</p>` : html`<div style="height:8px"></div>`}
    <div class="meta">
      <span>${locParts(t.location_name)} · ${fmtKm(t.radius_km)}</span>
      <span>${fmtRange(t.date_from, t.date_to)}</span>
      ${pending ? html`<span class="cov-pending">Coverage pending</span>` : html`<span class="cov-ready">Coverage ready</span>`}
      <span class="muted">${plural(area.sources || 0, 'source', 'sources')} checked · ${area.last_run_at ? `last run ${fmtTs(area.last_run_at)}` : 'no run yet'}</span>
    </div>
  </div>
  <div class="actions">
    ${v.demo ? html`<a class="btn btn-outline" href="${href.run(t.id)}">${ICON.refresh}Refresh events (demo)</a>` : ''}
    <button type="button" class="btn btn-primary" data-action="markViewed" id="mark-viewed">${v.viewedAt ? 'Viewed just now' : 'Mark as viewed'}</button>
  </div>
</section>`);
}

function renderToolbar(v, events, loading) {
  const c = (v.trip && v.trip.counts) || {};
  const chips = [['all', `All (${c.events ?? 0})`], ['new', `New (${c.new ?? 0})`], ['changed', `Changed (${c.changed ?? 0})`]];
  const count = loading ? 'Loading…' : `${plural(events.length, 'event', 'events')} · ranked for this traveller`;
  setHTML('#trip-toolbar', html`
<div class="toolbar" role="toolbar" aria-label="Filters">
  <div class="chips">
    ${chips.map(([k, label]) => html`<button type="button" class="chip" data-action="filter" data-value="${k}" aria-pressed="${v.filter === k ? 'true' : 'false'}">${label}</button>`)}
    <button type="button" class="chip" data-action="veryLikely" aria-pressed="${v.veryLikely ? 'true' : 'false'}">Very likely only</button>
  </div>
  <p>${count}</p>
</div>`);
}

function renderEventList(v, events) {
  if (!events.length) {
    const filtered = v.filter !== 'all' || v.veryLikely;
    const pending = v.trip.coverage === 'pending';
    setHTML('#trip-events', html`<div class="state">${filtered ? 'No events match these filters.'
      : pending ? 'No events yet. This area is still being scouted; events appear here when the first collection finishes.'
      : 'No events found for this trip yet.'}</div>`);
    return;
  }
  setHTML('#trip-events', html`<div class="event-list">${events.map((ev) => eventCard(ev, v.trip))}</div>`);
}

function sourceChip(s) {
  const trust = s.trust || {};
  return html`<span class="src-chip">
    ${extLink(s.page_url || s.url, s.name || s.url)}
    ${s.kind ? html`<span class="muted">${humanize(s.kind)}</span>` : ''}
    <span class="pill xs ${bandClass(trust)}" title="Source trust ${trust.score ?? ''}">${bandName(trust)}</span>
    ${s.verified_by ? html`<span class="verified">${ICON.checkSm}Verified by ${s.verified_by}</span>` : ''}
  </span>`;
}

function eventCard(ev, trip) {
  const te = ev.trip || {};
  const conf = ev.confidence || {};
  const hasRank = te.rank !== null && te.rank !== undefined;
  const during = duringText(ev, trip);
  const where = [ev.venue, ev.town].filter(Boolean).join(', ') || 'Location not stated';
  const dist = fmtKm(ev.distance_km);
  const price = ev.price || {};
  return html`
<article class="event-card">
  <div class="rank${hasRank ? '' : ' none'}" role="img" aria-label="${hasRank ? `Rank ${te.rank}` : 'Not ranked yet'}">${hasRank ? te.rank : '–'}</div>
  <div class="event-body">
    <div class="row-between">
      <div style="min-width:0">
        <div class="title-row">
          <h2>${ev.name}</h2>
          ${te.status && te.status !== 'seen' ? statusBadge(te.status) : ''}
        </div>
        <p class="cat">${categoryLabel(ev.category)}${ev.kind === 'recurring' ? ' · recurring' : ''}</p>
      </div>
      <span class="pill ${bandClass(conf)}" title="Confidence score">${bandName(conf)} · ${conf.score ?? '?'}</span>
    </div>
    <div class="facts">
      <div><div class="k">When</div><div>${whenText(ev)}</div>${during ? html`<div class="muted">${during}</div>` : ''}</div>
      <div><div class="k">Where</div><div>${where}</div>${dist ? html`<div class="muted">${dist} from trip centre</div>` : ''}</div>
      <div><div class="k">Price</div><div>${priceText(price)}</div>${price.note ? html`<div class="muted">${price.note}</div>` : ''}</div>
    </div>
    ${te.status === 'changed' && te.change ? html`<p class="change"><strong>Changed:</strong> ${te.change}</p>` : ''}
    <p class="reason"><span class="k">Why for this trip:</span> ${hasRank ? (te.rank_reason || 'No reason given.') : 'Not ranked yet'}</p>
    <div class="event-foot">
      <div class="sources"><span class="muted" style="font-weight:600">Sources</span>${(ev.sources || []).map(sourceChip)}</div>
      <a class="details-link" href="${href.event(ev.id, trip && trip.id)}">Details and history<span class="sr-only"> for ${ev.name}</span></a>
    </div>
  </div>
</article>`;
}

async function markViewed(v, btn) {
  btn.disabled = true;
  btn.textContent = 'Marking…';
  try {
    await api(`/trips/${enc(v.route.tripId)}/viewed`, { method: 'POST' });
    if (!v.alive) return;
    v.viewedAt = Date.now();
    setHTML('#trip-notice', html`<p class="notice notice-ok" role="status">Marked as viewed. New and changed badges are cleared until the next run finds something.</p>`);
    await loadTripEvents(v);
  } catch (err) {
    if (!v.alive) return;
    v.viewedAt = Date.now();
    setHTML('#trip-notice', errorNotice(err));
    btn.disabled = false;
    btn.textContent = 'Mark as viewed';
  }
}

// ---------------------------------------------------------------------------
// Screen: Event detail
// ---------------------------------------------------------------------------
function screenEvent(v) {
  const { tripId } = v.route;
  const trip = tripId ? cachedTrip(tripId) : null;
  main.innerHTML = String(html`
<div class="page">
  ${tripId ? backLink(href.trip(tripId), trip ? trip.name : 'Trip events') : backLink(href.trips(), 'All trips')}
  <div id="event-body">${loadingBlock('Loading event…')}</div>
</div>`);
  v.verifyOpen = null; // source id whose planner-name input is open
  v.srcMsg = {};       // source id -> error
  v.busy = null;
  v.actions.reloadEvent = () => loadEvent(v);
  v.actions.verify = (el) => verifyClick(v, el.dataset.id);
  v.actions.unverify = (el) => setVerified(v, el.dataset.id, false);
  v.actions.cancelVerify = () => { v.verifyOpen = null; renderEvent(v); };
  v.actions.plannerName = (form) => {
    const name = String(new FormData(form).get('planner') || '').trim();
    if (!name) { form.querySelector('input').setAttribute('aria-invalid', 'true'); form.querySelector('input').focus(); return; }
    lsSet('ef-planner', name);
    const id = v.verifyOpen;
    v.verifyOpen = null;
    setVerified(v, id, true);
  };
  loadEvent(v);
}

async function loadEvent(v) {
  const { eventId, tripId } = v.route;
  if (!v.data) setHTML('#event-body', loadingBlock('Loading event…'));
  try {
    const data = await api(`/events/${enc(eventId)}${tripId ? `?trip=${enc(tripId)}` : ''}`);
    if (!v.alive) return;
    v.data = data;
    document.title = `${data.event.name} · Event Feed`;
    renderEvent(v);
  } catch (err) {
    if (!v.alive) return;
    setHTML('#event-body', errorBlock(err, html`<button type="button" class="btn btn-secondary" data-action="reloadEvent">Try again</button>`));
  }
}

function confidenceExplanation(ev) {
  const conf = ev.confidence || {};
  if (conf.explanation) return html`${conf.explanation}`; // computed by the server from the same rule it scores with
  const srcs = (ev.sources || []).filter((s) => s.trust && typeof s.trust.score === 'number');
  if (!srcs.length) return html`Confidence <strong>${conf.score ?? '?'}</strong>. No scored source yet.`;
  const best = srcs.reduce((a, b) => (b.trust.score > a.trust.score ? b : a));
  const diff = best.trust.score - (conf.score ?? best.trust.score);
  const kind = best.kind ? ` (${String(best.kind).replace(/_/g, ' ')})` : '';
  if (diff > 0) {
    return html`Best source <strong>${best.trust.score}</strong>${kind} <strong>− ${diff}</strong>${ev.conflict_note ? ' because sources disagree (see below).' : '.'}`;
  }
  if (diff < 0) return html`Best source <strong>${best.trust.score}</strong>${kind} <strong>+ ${-diff}</strong> because other sources agree.`;
  return html`Taken from the best source, <strong>${best.trust.score}</strong>${kind}.`;
}

function renderEvent(v) {
  const { event: ev, changes = [] } = v.data;
  const { tripId } = v.route;
  const te = ev.trip || null;
  if (v.data.trip_summary) cacheTrip(v.data.trip_summary);
  const trip = v.data.trip_summary || (tripId ? cachedTrip(tripId) : null);
  const conf = ev.confidence || {};
  const price = ev.price || {};
  const lastRead = (ev.sources || []).map((s) => s.read_at).filter(Boolean).sort().pop();
  const during = duringText(ev, trip);
  const hasRank = te && te.rank !== null && te.rank !== undefined;
  const sorted = [...changes].sort((a, b) => String(b.changed_at || '').localeCompare(String(a.changed_at || '')));

  setHTML('#event-body', html`
<section class="ev-head" aria-label="Event">
  <div class="main">
    <p class="kicker">${categoryLabel(ev.category)}${ev.kind ? ` · ${humanize(ev.kind).toLowerCase()}` : ''}</p>
    <h1>${ev.name}</h1>
    <div class="tags">
      ${te && te.status && te.status !== 'seen' ? statusBadge(te.status) : ''}
      <span class="muted">${humanize(ev.event_status || 'active')}${ev.last_verified ? ` · last verified ${fmtTs(ev.last_verified)}` : lastRead ? ` · last read ${fmtTs(lastRead)}` : ''}</span>
    </div>
  </div>
  <div class="conf-box">
    <div class="row-between" style="align-items:center">
      <span class="k">Confidence</span>
      <span class="pill ${bandClass(conf)}">${bandName(conf)} · ${conf.score ?? '?'}</span>
    </div>
    <p>${confidenceExplanation(ev)}</p>
  </div>
</section>

<div class="cols tight">
  <div class="col-main">
    <section class="card pad-sm" aria-label="Details">
      <h2 class="section">Details</h2>
      ${ev.summary ? html`<p style="margin:0 0 14px;font-size:14px">${ev.summary}</p>` : ''}
      <dl class="dl">
        <div><dt>When</dt><dd>${whenText(ev)}</dd>
          ${ev.recurrence ? html`<dd class="muted">Recurrence as the source states it</dd>` : ''}
          ${ev.recurrence && ev.start ? html`<dd class="muted">${fmtRange(ev.start, ev.end, ev.date_precision)}${ev.start_time ? ` · starts ${ev.start_time}` : ''}</dd>` : ''}
          ${ev.date_precision && ev.date_precision !== 'day' ? html`<dd class="muted">Date published to the ${ev.date_precision} only</dd>` : ''}</div>
        ${during ? html`<div><dt>During this trip</dt><dd>${during}</dd></div>` : ''}
        <div><dt>Where</dt><dd>${[ev.venue, ev.town].filter(Boolean).join(', ') || 'Location not stated'}</dd>
          <dd class="muted">${[fmtKm(ev.distance_km) && `${fmtKm(ev.distance_km)} from trip centre`, ev.location_precision && `located by ${String(ev.location_precision).replace(/_/g, ' ')}`].filter(Boolean).join(' · ')}</dd></div>
        <div><dt>Price</dt><dd>${price.type === 'unknown' || !price.type ? 'Unknown' : priceText(price)}</dd>
          <dd class="muted">${price.note || (price.type === 'unknown' || !price.type ? 'No source states a price' : '')}</dd></div>
        <div><dt>Booking</dt><dd>${safeUrl(price.booking_url) ? extLink(price.booking_url, 'Booking page') : 'None listed'}</dd></div>
        ${te ? html`<div><dt>For this trip</dt><dd>${hasRank ? `Rank ${te.rank}${te.rank_total ? ` of ${te.rank_total}` : ''}` : 'Not ranked yet'}${te.suitability === 'poor' ? ' · poor fit' : ''}</dd>
          ${te.rank_reason ? html`<dd class="muted">${te.rank_reason}</dd>` : ''}</div>` : ''}
      </dl>
      ${te && te.status === 'changed' && te.change ? html`<p class="change" style="margin-top:14px"><strong>Changed:</strong> ${te.change}</p>` : ''}
    </section>

    ${ev.conflict_note ? html`
    <section class="conflict" aria-label="Source conflict">${ICON.warn}
      <div><p class="t">Sources disagree</p><p>${ev.conflict_note}</p></div>
    </section>` : ''}

    <section class="card pad-sm src-section" aria-label="Sources">
      <div class="row-between" style="align-items:baseline">
        <h2>Sources</h2>
        <span class="hint">Verify a source you know. Its trust score rises to at least 80.</span>
      </div>
      ${(ev.sources || []).length ? (ev.sources || []).map((s) => sourceCard(v, s)) : html`<p class="muted" style="margin:0">No sources listed.</p>`}
    </section>
  </div>

  <aside class="col-side card pad-sm history" aria-label="Change history">
    <h2>Change history</h2>
    <p class="intro">Every change, with the source behind it. Nothing is deleted.</p>
    ${sorted.length ? html`<ol>${sorted.map(changeItem)}</ol>` : html`<p class="muted" style="margin:0;font-size:14px">No changes recorded yet.</p>`}
  </aside>
</div>`);
}

function sourceCard(v, s) {
  const trust = s.trust || {};
  const b = s.score_breakdown || null;
  const me = lsGet('ef-planner');
  const verified = !!s.verified_by;
  const busy = v.busy === s.id;
  const err = v.srcMsg[s.id];
  const small = [
    s.read_at ? `Read ${fmtTs(s.read_at)}` : '',
    b ? `Authority ${b.authority ?? '–'} · Freshness ${b.freshness ?? '–'} · Corroboration ${b.corroboration ?? '–'} · Extraction ${b.extraction ?? '–'}` : '',
  ].filter(Boolean).join(' · ');
  return html`
<article class="src-card">
  <div class="row-between" style="align-items:center">
    <div class="title-row">
      ${extLink(s.url, s.name || s.url, 'name')}
      ${s.kind ? html`<span class="muted" style="font-size:13px">${humanize(s.kind)}</span>` : ''}
    </div>
    <span class="pill src ${bandClass(trust)}">${bandName(trust)} · ${trust.score ?? '?'}</span>
  </div>
  ${s.quote ? html`<blockquote>“${s.quote}”</blockquote>` : ''}
  ${small || (s.page_url && s.page_url !== s.url) ? html`<p class="small">${small}${s.page_url && s.page_url !== s.url && safeUrl(s.page_url) ? html`${small ? ' · ' : ''}${extLink(s.page_url, 'Page the quote came from')}` : ''}</p>` : ''}
  ${err ? errorNotice(err) : ''}
  ${v.verifyOpen === s.id ? html`
  <form class="planner-form" data-action="plannerName">
    <div class="field"><label for="pl-${s.id}">Your name (shown on the badge)</label>
      <input id="pl-${s.id}" name="planner" type="text" autocomplete="name" required placeholder="e.g. A. Planner"></div>
    <button type="submit" class="btn btn-primary">Save and verify</button>
    <button type="button" class="btn btn-secondary" data-action="cancelVerify">Cancel</button>
  </form>` : ''}
  <div class="row-between" style="align-items:center">
    ${verified
      ? html`<span class="vline">${ICON.check}Verified by ${s.verified_by}${me && me === s.verified_by ? ' (you)' : ''}${s.verified_at ? ` · ${fmtTs(s.verified_at)}` : ''}</span>`
      : html`<span class="muted" style="font-size:14px">Not verified by a planner</span>`}
    ${verified
      ? html`<button type="button" class="btn btn-secondary" data-action="unverify" data-id="${s.id}"${busy ? raw(' disabled') : ''}>${busy ? 'Removing…' : 'Remove verification'}<span class="sr-only"> for ${s.name}</span></button>`
      : html`<button type="button" class="btn btn-primary" data-action="verify" data-id="${s.id}"${busy ? raw(' disabled') : ''}>${busy ? 'Verifying…' : 'Verify source'}<span class="sr-only"> ${s.name}</span></button>`}
  </div>
</article>`;
}

function verifyClick(v, id) {
  if (!lsGet('ef-planner')) {
    v.verifyOpen = id;
    renderEvent(v);
    main.querySelector(`#pl-${CSS.escape(id)}`)?.focus();
    return;
  }
  setVerified(v, id, true);
}

async function setVerified(v, id, on) {
  v.busy = id;
  delete v.srcMsg[id];
  renderEvent(v);
  try {
    await api(`/sources/${enc(id)}/verify`, on ? { method: 'POST', body: { verified_by: lsGet('ef-planner') } } : { method: 'DELETE' });
    if (!v.alive) return;
    v.busy = null;
    // Trust and event confidence are recomputed server-side, so reload the whole event.
    await loadEvent(v);
  } catch (err) {
    if (!v.alive) return;
    v.busy = null;
    v.srcMsg[id] = err;
    renderEvent(v);
  }
}

function changeItem(c) {
  const field = String(c.field || '');
  const label = humanize(field);
  const has = (x) => x !== null && x !== undefined && x !== '';
  const title = has(c.old) && has(c.new) ? `${label}: ${c.old} → ${c.new}`
    : has(c.new) ? `${label}: ${c.new}`
    : has(c.old) ? `${label}: ${c.old} removed` : label;
  const dot = field === 'status' || field === 'created' ? '' : /source/.test(field) ? ' add' : ' chg';
  const meta = [fmtTs(c.changed_at), c.source_name ? `source: ${c.source_name}` : '', c.agent ? agentLabel(c.agent) : ''].filter(Boolean).join(' · ');
  return html`<li><span class="dot${dot}" aria-hidden="true"></span><div><div class="t">${title}</div><div class="muted">${meta}</div></div></li>`;
}

// ---------------------------------------------------------------------------
// Screen: Pipeline run (demo)
// ---------------------------------------------------------------------------
const STEP_ORDER = ['scout', 'finder', 'reviewer', 'matcher', 'tailor'];
const STEP_BADGE = { done: ['Done', 't-vl'], running: ['Running', 't-new'], pending: ['Waiting', 't-quiet'], skipped: ['Skipped', 't-quiet'], failed: ['Failed', 't-ul'] };
const STEP_ICON = { done: ICON.stepDone, running: ICON.stepRunning, pending: ICON.stepPending, skipped: ICON.stepSkipped, failed: ICON.stepFailed };

function screenRun(v) {
  const tripId = v.route.tripId;
  v.trip = cachedTrip(tripId);
  v.run = null;
  v.err = null;
  v.starting = false;
  if (!v.demo) {
    main.innerHTML = String(html`<div class="page">${backLink(href.trip(tripId), v.trip ? v.trip.name : 'Trip events')}
      ${errorBlock({ error: 'The demo pipeline screen is switched off.', fix: 'Start the server with ENABLE_DEMO_ENDPOINTS=1 to use it. In production, runs start on a schedule.' })}</div>`);
    return;
  }
  v.actions.start = () => startRun(v);
  v.actions.resumePoll = () => { v.err = null; poll(v); };
  renderRun(v);
  // Fresh trip summary for the header (area name, sources).
  api(`/trips/${enc(tripId)}/events?detail=concise`).then((d) => {
    if (!v.alive || !d || !d.trip) return;
    v.trip = d.trip; cacheTrip(d.trip); renderRun(v);
  }).catch(() => {});
  // Resume a run started earlier in this browser session.
  const saved = ssGet(`ef-run-${tripId}`);
  if (saved) { v.runId = saved; poll(v); }
}

async function startRun(v) {
  if (v.starting || (v.run && v.run.status === 'running')) return;
  v.starting = true;
  v.err = null;
  renderRun(v);
  try {
    const res = await api(`/trips/${enc(v.route.tripId)}/refresh`, { method: 'POST' });
    if (!v.alive) return;
    v.runId = res.run_id;
    ssSet(`ef-run-${v.route.tripId}`, v.runId);
    v.starting = false;
    poll(v);
  } catch (err) {
    if (!v.alive) return;
    v.starting = false;
    v.err = err;
    renderRun(v);
  }
}

async function poll(v) {
  if (v.timer) { clearTimeout(v.timer); v.timer = null; }
  try {
    const run = await api(`/pipeline-runs/${enc(v.runId)}`);
    if (!v.alive) return;
    v.run = run;
    v.err = null;
    renderRun(v);
    if (run.status !== 'done' && run.status !== 'failed') v.timer = setTimeout(() => poll(v), 2000);
    else ssSet(`ef-run-${v.route.tripId}`, ''); // finished: don't resume it next visit
  } catch (err) {
    if (!v.alive) return;
    if (err.status === 404 && !v.run) { // stale saved run id
      ssSet(`ef-run-${v.route.tripId}`, '');
      v.runId = null;
      renderRun(v);
      return;
    }
    v.err = err;
    v.err.retryPoll = true;
    renderRun(v);
  }
}

function runPct(run) {
  if (!run) return 0;
  if (run.status === 'done') return 100;
  const steps = run.steps || [];
  if (!steps.length) return 0;
  const sum = steps.reduce((acc, s) => {
    if (s.status === 'done' || s.status === 'skipped' || s.status === 'failed') return acc + 1;
    if (s.status === 'running') return acc + (s.total ? Math.min(1, (s.done || 0) / s.total) : 0);
    return acc;
  }, 0);
  return Math.round((sum / steps.length) * 100);
}

function renderRun(v) {
  const t = v.trip;
  const run = v.run;
  const status = run ? run.status : 'idle';
  const isRunning = v.starting || status === 'running';
  const isDone = status === 'done';
  const pct = runPct(run);
  const counts = (run && run.counts) || {};
  const steps = run && run.steps && run.steps.length
    ? run.steps
    : STEP_ORDER.map((name) => ({ name, status: 'pending', note: '' }));
  const statusText = v.starting ? 'Starting…' : isDone ? 'Finished' : status === 'failed' ? 'Failed' : status === 'running' ? `Running · ${pct}%` : 'Not started';
  const startLabel = isRunning ? 'Running…' : (isDone || status === 'failed') ? 'Run again' : 'Start refresh';
  const area = (t && t.area) || {};
  const sub = t ? [`${area.name ? townOf(area.name) : townOf(t.location_name)} area`, `trip dates ${fmtRange(t.date_from, t.date_to)}`, area.sources !== undefined ? plural(area.sources, 'source', 'sources') : ''].filter(Boolean).join(' · ') : '';
  const tripId = v.route.tripId;

  main.innerHTML = String(html`
<div class="page">
  ${backLink(href.trip(tripId), t ? t.name : 'Trip events')}
  <div class="run-head">
    <div>
      <h1>Refresh events</h1>
      ${sub ? html`<p>${sub}</p>` : ''}
    </div>
    <div class="actions">
      ${isDone ? html`<a class="btn btn-outline" href="${href.trip(tripId)}">View updated events</a>` : ''}
      <button type="button" class="btn btn-primary btn-wide" data-action="start"${isRunning ? raw(' disabled') : ''}>${startLabel}</button>
    </div>
  </div>

  <p class="notice notice-demo"><strong>Demo only.</strong> This screen is for demonstrations and is switched on with ENABLE_DEMO_ENDPOINTS=1. In production, runs start weekly and when a trip needs a new area.</p>

  ${v.err ? html`<div>${errorNotice(v.err)}${v.err.retryPoll ? html`<p style="margin:-8px 0 16px"><button type="button" class="btn btn-secondary" data-action="resumePoll">Check progress again</button></p>` : ''}</div>` : ''}
  ${status === 'failed' ? html`<p class="notice notice-error" role="alert"><strong>The run failed.</strong>The log shows the last step that ran.</p>` : ''}

  <div class="cols tight">
    <div class="col-main">
      <section class="card pad-sm" aria-label="Progress">
        <div class="progress-head">
          <h2>Progress</h2>
          <span role="status">${statusText}</span>
        </div>
        <div class="bar" role="progressbar" aria-label="Run progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><div style="width:${pct}%"></div></div>
        <ol class="steps">${steps.map((s) => {
          const st = STEP_BADGE[s.status] ? s.status : 'pending';
          const detail = [s.total ? `${s.done ?? 0} of ${s.total}` : '', s.note || ''].filter(Boolean).join(' · ');
          return html`<li>
            <span class="icon" aria-hidden="true">${STEP_ICON[st]}</span>
            <div class="body">
              <div class="row-between"><span class="label">${STEP_LABEL[s.name] || humanize(s.name)}</span><span class="pill ${STEP_BADGE[st][1]}">${STEP_BADGE[st][0]}</span></div>
              ${detail ? html`<div class="detail">${detail}</div>` : ''}
            </div>
          </li>`;
        })}</ol>
      </section>

      <section class="log" aria-label="Log">
        <h2>Run log</h2>
        ${run && (run.log || []).length
          ? html`<ol class="mono">${run.log.map((line) => html`<li>${line}</li>`)}</ol>`
          : html`<p class="empty mono">Nothing yet. Start a refresh to see each agent's output.</p>`}
      </section>
    </div>

    <aside class="col-side-sm">
      <section class="counts" aria-label="Counts">
        <div class="count"><div class="k">New events</div><div class="v">${counts.events_created ?? 0}</div></div>
        <div class="count"><div class="k">Changed</div><div class="v">${counts.events_updated ?? 0}</div></div>
        <div class="count"><div class="k">Rejected</div><div class="v">${counts.rejected ?? 0}</div></div>
        <div class="count"><div class="k">Cost so far</div><div class="v">$${Number((run && run.cost_usd) || 0).toFixed(3)}</div></div>
      </section>
      <section class="card behind" aria-label="API calls">
        <h2>Behind this screen</h2>
        <p><code>POST /trips/${tripId}/refresh</code> ${v.runId ? html`returned run ${v.runId}.` : 'starts a run.'}</p>
        <p><code>GET /pipeline-runs/${v.runId || '{run_id}'}</code> is polled every 2 seconds.</p>
        <p class="muted">One run per area at a time: pressing Start again returns the run already in progress.</p>
      </section>
    </aside>
  </div>
</div>`);
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------
if (!location.hash) history.replaceState(null, '', location.pathname + location.search + '#/trips');
route().then(focusMain);
