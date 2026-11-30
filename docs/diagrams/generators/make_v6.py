import sys
from xml.sax.saxutils import escape
out = sys.argv[1]
cells, n = [], [1]
def nid():
    n[0] += 1; return f"c{n[0]}"
def box(x, y, w, h, html, style):
    i = nid()
    cells.append(f'<mxCell id="{i}" value="{escape(html, {chr(34): "&quot;"})}" style="{style}" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    return i
def edge(s, t, label="", style="", pts=None):
    i = nid()
    geo = '<mxGeometry relative="1" as="geometry">'
    if pts:
        geo += '<Array as="points">' + "".join(f'<mxPoint x="{a}" y="{b}"/>' for a, b in pts) + '</Array>'
    geo += '</mxGeometry>'
    base = "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;fontSize=10;endArrow=block;endFill=1;labelBackgroundColor=#ffffff;"
    cells.append(f'<mxCell id="{i}" value="{escape(label, {chr(34): "&quot;"})}" style="{base}{style}" edge="1" parent="1" source="{s}" target="{t}">{geo}</mxCell>')
def fmt(f):
    if f.startswith("+"): return f'<font color="#1a7f37"><b>+ {f[1:]}</b></font>'
    if f.startswith("-"): return f'<font color="#999999"><s>{f[1:]}</s></font>'
    if f.startswith("~"): return f'<i><font color="#555555" style="font-size:9px">{f[1:]}</font></i>'
    return f
def card(title, lines): return f"<b>{title}</b><hr>" + "<br>".join(fmt(l) for l in lines)

ENT = "rounded=1;whiteSpace=wrap;html=1;fontSize=10;align=left;verticalAlign=top;spacingLeft=8;spacingTop=4;arcSize=6;"
ORANGE = ENT + "fillColor=#ffe6cc;strokeColor=#d79b00;"
GREEN  = ENT + "fillColor=#d5e8d4;strokeColor=#82b366;"
YELLOW = ENT + "fillColor=#fff2cc;strokeColor=#d6b656;"
BLUE   = ENT + "fillColor=#dae8fc;strokeColor=#6c8ebf;"
CODE   = ENT + "fillColor=#f5f5f5;strokeColor=#666666;"
AGENT  = ENT + "fillColor=#e1d5e7;strokeColor=#9673a6;"
API    = ENT + "fillColor=#ffffff;strokeColor=#000000;strokeWidth=1.5;"
GROUP  = "rounded=1;whiteSpace=wrap;html=1;verticalAlign=top;align=center;fontStyle=1;fontSize=13;arcSize=2;spacingTop=6;"
NOTE   = "rounded=1;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacingLeft=8;spacingTop=4;fontSize=10;fillColor=#ffffff;strokeColor=#999999;"


box(20, 0, 1200, 30, '<b style="font-size:18px">Event Feed — v6 (as built)</b> <font color="#555555">&nbsp;what the code does today · server rechecks evidence · Tailor in parallel · tags only as stated</font>',
    "text;html=1;align=left;verticalAlign=middle;")
box(290, 40, 760, 960, "Database (SQLite) — 7 tables", GROUP + "fillColor=none;strokeColor=#333333;verticalAlign=bottom;spacingBottom=6;")
box(1080, 40, 320, 960, "API server (FastAPI) — plain code", GROUP + "fillColor=#fafafa;strokeColor=#666666;verticalAlign=bottom;spacingBottom=6;")
box(1430, 40, 350, 960, "Agent pipeline (LLM)", GROUP + "fillColor=#fff5f5;strokeColor=#b85450;verticalAlign=bottom;spacingBottom=6;")

planner = box(20, 200, 240, 120, card("Clients", [
    "Web UI (planners)", "Planning agents (Claude / Codex)", "~call the Planner API only — never the database"]), API)
trip = box(310, 90, 220, 230, card("Trip", [
    "trip_id", "name", "organizer", "description / preferences", "age_group",
    "location name, +lat, lng", "radius_km", "+date_from, date_to",
    "+area_id", "+last_viewed_at", "~one location per trip (no multi-stop)"]), ORANGE)
te = box(560, 90, 220, 150, card("TripEvent (junction)", [
    "trip_id &nbsp;PK", "event_id &nbsp;PK", "rank", "+rank_reason",
    "status: <b>new | seen | changed | removed</b>"]), GREEN)
ev = box(810, 90, 220, 360, card("Event", [
    "event_id", "name", "summary", "category: festival | sport | food &amp; wine | arts | nature | fitness", "tags: audience <b>only as the page states it</b>",
    "+price: free | paid | unknown", "+price_min–max (ZAR), price_note", "+booking_url",
    "+kind: single | recurring | run | season", "start, end, +date_precision (day | month)", "+recurrence (as the source states it)",
    "+venue, lat, lng, location_precision", "+area_id",
    "+confidence (0–100) + band", "+status: unverified | active | cancelled | inactive",
    "last_verified", "~stored only if it matches ≥ 1 trip"]), YELLOW)
area = box(310, 380, 220, 200, card("Area", [
    "+area_id, name", "+lat, lng, radius_km", "+status: pending | active | dormant",
    "+last_scouted_at",
    "~created by the first trip it covers", "~window = its trips' date ranges (derived, not stored)",
    "~dormant when its last trip ends"]), BLUE)
es = box(560, 490, 220, 150, card("EventSource (evidence)", [
    "+event_id", "+source_id", "+page_url", "+evidence_quote (verbatim)", "+read_at"]), BLUE)
chg = box(810, 490, 220, 140, card("EventChange", [
    "+event_id", "+changed_at", "+field, old → new", "+source_id"]), BLUE)
src = box(310, 630, 220, 230, card("Source", [
    "+source_id, name, url", "+area_id <i>or</i> scope = national (+ search url)",
    "+kind: organiser | official | venue | ticketing | media | aggregator",
    "+trust_score (0–100) + band", "+score_breakdown (per check)",
    "+excluded (robots.txt / terms only)", "+planner_verified_by, _at (badge; score floor 80)", "~used regardless of score; score carries to events"]), BLUE)

ER = "endArrow=ERmany;startArrow=ERmandOne;endFill=0;startFill=0;"
edge(trip, te, "1 : many", ER)
edge(ev, te, "1 : many", ER)
edge(area, trip, "1 : many", ER + "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
edge(area, src, "1 : many", ER + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
edge(ev, es, "1 : many", ER + "exitX=0.25;exitY=1;entryX=0.75;entryY=0;")
edge(src, es, "1 : many", ER + "exitX=1;exitY=0.3;entryX=0.5;entryY=1;")
edge(ev, chg, "1 : many", ER)

papi = box(1100, 85, 280, 165, card("Planner API <font color='#1a7f37'><b>(inside the server)</b></font>", [
    "CreateTrip → coverage · UpdateTripDetails",
    "<b>GetTripEvents</b>: one joined response (details, price, confidence, rank + reason, flags, <b>sources + links + quotes</b>)",
    "GetEventDetails (history) · MarkTripViewed",
    "<font color='#1a7f37'><b>+ VerifySource / UnverifySource</b></font> (planner badge)",
    "<font color='#1a7f37'><b>+ RefreshTrip → run_id · GetPipelineRun</b></font> <i>(demo only)</i>"]), API)
aapi = box(1100, 260, 280, 150, card("Agent API", [
    "GET /areas · GET /areas/{id}/windows · PATCH /areas/{id}",
    "GET, POST /sources · <font color='#1a7f37'><b>POST /sources/{id}/page-check</b></font>",
    "POST /events (+ source + quote)",
    "GET /events?status=unverified · PATCH /events/{id} · <font color='#1a7f37'><b>POST /events/{id}/recheck</b></font>",
    "POST /areas/{id}/match · GET /trip-events · PUT rank",
    "~headers X-Agent, X-Skill-Version, X-Model stored on every write"]), API)
cov = box(1100, 430, 280, 100, card("Coverage check (on CreateTrip)", [
    "Active Area covers the trip circle? → reuse it, match now",
    "Otherwise → new Area (pending) → Source Scout",
    "Returns coverage: ready | pending"]), CODE)
checks = box(1100, 550, 280, 180, card("Write checks (plain code)", [
    "1. Fetch page; quote must be on it; dates valid; category in scope",
    "2. Geocode venue (never the LLM); <b>keep only if it matches ≥ 1 trip</b>",
    "3. Duplicate? attach source; organiser beats aggregator, else record conflict",
    "4. Changed? → EventChange · <font color='#1a7f37'><b>tags kept only if on the page</b></font>",
    "5. <font color='#1a7f37'><b>robots.txt checked by the server</b></font> on POST /sources"]), CODE)
score = box(1100, 750, 280, 100, card("Source scoring", [
    "trust_score = authority + freshness + corroboration + extraction quality",
    "Recomputed weekly from how often its events are confirmed or contradicted"]), CODE)
match = box(1100, 865, 280, 105, card("Trip Matcher (one SQL query)", [
    "distance(event, trip) ≤ radius_km", "AND event dates overlap trip dates", "AND status = active",
    "→ insert / update TripEvent", "~after each run and on Create / UpdateTrip"]), CODE)
edge(papi, aapi, "", "endArrow=none;dashed=1;")
edge(aapi, cov, "", "")
edge(cov, checks, "", "")
edge(checks, score, "", "")
edge(score, match, "", "")
edge(checks, ev, "writes", "exitX=0;exitY=0.3;entryX=1;entryY=0.85;")
edge(papi, ev, "reads", "exitX=0;exitY=0.5;entryX=1;entryY=0.04;")
edge(planner, papi, "HTTP", "exitX=0.5;exitY=0;entryX=0.5;entryY=0;", pts=[(140, 55), (1240, 55)])
edge(match, te, "", "exitX=0;exitY=0.4;entryX=0.5;entryY=1;", pts=[(1060, 918), (1060, 465), (670, 465)])
edge(cov, area, "", "exitX=0;exitY=0.8;entryX=1;entryY=0.25;dashed=1;", pts=[(1060, 510), (1060, 430)])

trig = box(1450, 245, 310, 95, card("Scheduler (pipeline/run.py)", ["Weekly per active area · Demo: RefreshTrip", "<font color='#1a7f37'><b>Verifies each step's result</b></font>; run cost cap + per-job budget", "<i>progress → runs/&lt;id&gt;.json</i>"]), CODE)
scout = box(1450, 350, 310, 170, card("Source Scout  <font color='#1a7f37'><b>(new · uses source-trust skill)</b></font>", [
    "• Find candidate sources for the area (web search)", "• Reuse national sources (Quicket, SANParks, tourism boards)",
    "• Collect evidence per check: authority, freshness, corroboration, robots.txt",
    "• POST /sources — code computes the score", "~searches with location + dates only, never traveller data"]), AGENT)
find = box(1450, 540, 310, 150, card("Event Finder", [
    "• Per source, per active area", "• Look only inside the area's trip date windows",
    "• page-check first; stop if unchanged · extract + quote → POST /events", "~cheap model; skip page if unchanged"]), AGENT)
rev = box(1450, 710, 310, 120, card("Event Reviewer", [
    "• <font color='#1a7f37'><b>POST /events/{id}/recheck</b></font>: server re-reads pages", "• Judge scope, duplicates, conflicts",
    "• PATCH → active, cancelled or inactive"]), AGENT)
tail = box(1450, 850, 310, 110, card("Trip Tailor", [
    "• <font color='#1a7f37'><b>One job per trip, in parallel</b></font>", "• Rank vs description + age group", "• PUT rank + reason"]), AGENT)
edge(trig, scout, "", "")
edge(scout, find, "", "")
edge(scout, aapi, "POST /sources", "exitX=0;exitY=0.3;entryX=1;entryY=0.3;", pts=[(1420, 401), (1420, 305)])
edge(find, aapi, "POST /events", "exitX=0;exitY=0.3;entryX=1;entryY=0.55;", pts=[(1410, 585), (1410, 342)])
edge(rev, aapi, "unverified / PATCH", "exitX=0;exitY=0.3;entryX=1;entryY=0.75;", pts=[(1400, 746), (1400, 372)])
edge(tail, aapi, "", "exitX=0;exitY=0.3;entryX=1;entryY=0.92;", pts=[(1390, 886), (1390, 398)])

box(20, 400, 240, 230, "<b>Confidence bands</b><br><b>80–100</b> Very likely<br><b>60–79</b> &nbsp;Likely<br><b>40–59</b> &nbsp;Uncertain<br><b>0–39</b> &nbsp;&nbsp;&nbsp;Unlikely<br><br><b>Source score (0–100)</b><br>Authority ≤ 40 · Freshness ≤ 20<br>Corroboration ≤ 25 · Extraction ≤ 15<br><br><b>Event confidence</b><br>best source score, −20 if sources conflict, otherwise +10 if a second independent source agrees",
    NOTE)
box(20, 780, 240, 170, "<b>Scope</b><br><b>In:</b> festivals, sport, food &amp; wine, arts, nature seasons, fitness / exercise (incl. parkrun)<br><b>Out:</b> church events, civic / municipal events (council, voting days), informal events (pub quizzes)<br><i>Judged by what the event is, not the venue — a concert in a church is in.</i>", NOTE)
box(20, 650, 240, 110, "<b>Legend</b><br>■ orange/green/yellow — your v1 entities<br>■ blue — new tables<br>■ grey — plain code &nbsp;■ purple — LLM agent<br><font color='#1a7f37'><b>+</b></font> = added vs your v1",
    NOTE)
xml = ('<mxfile host="Claude"><diagram name="Event Feed v6"><mxGraphModel dx="1600" dy="900" grid="1" gridSize="10" '
       'guides="1" page="1" pageWidth="1800" pageHeight="1020" math="0" shadow="0"><root><mxCell id="0"/>'
       '<mxCell id="1" parent="0"/>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>')
open(out, "w").write(xml); print("wrote", out)
