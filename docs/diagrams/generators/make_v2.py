import sys
from xml.sax.saxutils import escape
out = sys.argv[1]
cells, n = [], [1]
def nid():
    n[0] += 1; return f"c{n[0]}"
def box(x, y, w, h, html, style, parent="1"):
    i = nid()
    cells.append(f'<mxCell id="{i}" value="{escape(html, {chr(34): "&quot;"})}" style="{style}" vertex="1" parent="{parent}"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    return i
def edge(s, t, label="", style="", pts=None):
    i = nid()
    geo = '<mxGeometry relative="1" as="geometry">'
    if pts:
        geo += '<Array as="points">' + "".join(f'<mxPoint x="{a}" y="{b}"/>' for a, b in pts) + '</Array>'
    geo += '</mxGeometry>'
    base = "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;fontSize=10;endArrow=block;endFill=1;labelBackgroundColor=#ffffff;"
    cells.append(f'<mxCell id="{i}" value="{escape(label, {chr(34): "&quot;"})}" style="{base}{style}" edge="1" parent="1" source="{s}" target="{t}">{geo}</mxCell>')

def entity(title, fields, note=""):
    rows = "<br>".join(
        (f'<font color="#1a7f37"><b>+ {f[1:]}</b></font>' if f.startswith("+") else
         f'<font color="#999999"><s>{f[1:]}</s></font>' if f.startswith("-") else f) for f in fields)
    tail = f'<br><i><font color="#555555" style="font-size:9px">{note}</font></i>' if note else ""
    return f"<b>{title}</b><hr>{rows}{tail}"
def card(lines, title):
    return f"<b>{title}</b><hr>" + "<br>".join(lines)

ENT = "rounded=1;whiteSpace=wrap;html=1;fontSize=10;align=left;verticalAlign=top;spacingLeft=8;spacingTop=4;arcSize=6;"
ORANGE = ENT + "fillColor=#ffe6cc;strokeColor=#d79b00;"
GREEN  = ENT + "fillColor=#d5e8d4;strokeColor=#82b366;"
YELLOW = ENT + "fillColor=#fff2cc;strokeColor=#d6b656;"
BLUE   = ENT + "fillColor=#dae8fc;strokeColor=#6c8ebf;"
CODE   = ENT + "fillColor=#f5f5f5;strokeColor=#666666;"
AGENT  = ENT + "fillColor=#e1d5e7;strokeColor=#9673a6;"
API    = ENT + "fillColor=#ffffff;strokeColor=#000000;strokeWidth=1.5;"
GROUP  = "rounded=1;whiteSpace=wrap;html=1;verticalAlign=top;align=center;fontStyle=1;fontSize=13;arcSize=2;spacingTop=6;"

# Title
box(20, 0, 900, 30, '<b style="font-size:18px">Event Feed — v2 architecture</b> <font color="#555555">(revised from v1 sketch; green + = new / changed)</font>',
    "text;html=1;align=left;verticalAlign=middle;")

# Containers
box(290, 40, 1010, 880, "Data store (SQLite)", GROUP + "fillColor=none;strokeColor=#333333;")
box(1330, 40, 410, 880, "API server (FastAPI) — deterministic code", GROUP + "fillColor=#fafafa;strokeColor=#666666;")
box(1770, 40, 340, 880, "Agent pipeline (LLM) — weekly, per coverage area", GROUP + "fillColor=#fff5f5;strokeColor=#b85450;")

# Planner API
planner = box(20, 220, 240, 210, card([
    "CreateTrip", "UpdateTripDetails", "GetTripEvents",
    '<font color="#1a7f37"><b>+ GetTripChanges(since)</b></font>',
    "GetEventDetails",
    '<font color="#1a7f37"><b>+ ListEvents(place, from, to)</b></font>',
    '<font color="#1a7f37"><b>+ ArchiveTrip</b></font>',
    '<i><font color="#555555" style="font-size:9px">used by planners (web UI) and planning agents</font></i>'],
    "Planner API (read-mostly)"), API)

# Legend
leg = [("#ffe6cc","#d79b00","Your v1 entity (updated)"),("#dae8fc","#6c8ebf","New entity"),
       ("#f5f5f5","#666666","Deterministic code (no LLM)"),("#e1d5e7","#9673a6","LLM agent")]
box(20, 480, 240, 190, "<b>Legend</b>", "rounded=1;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacingLeft=8;fontSize=11;fillColor=#ffffff;strokeColor=#999999;")
for k, (f, s, t) in enumerate(leg):
    box(35, 512 + k*30, 22, 18, "", f"rounded=1;fillColor={f};strokeColor={s};")
    box(65, 508 + k*30, 190, 26, t, "text;html=1;align=left;verticalAlign=middle;fontSize=10;")
box(35, 632, 220, 30, '<font color="#1a7f37"><b>+ field</b></font> new &nbsp; <font color="#999999"><s>field</s></font> removed', "text;html=1;align=left;fontSize=10;")

# Principles note
box(20, 700, 240, 210, "<b>Rules this shape enforces</b><br>• Search once per place, not per trip<br>• Agents only write via the Agent API<br>• Server merges: no duplicate reaches Event<br>• No fact without a source observation<br>• Trip linking is SQL, not an LLM<br>• Never delete — deactivate + log<br>• Re-rank only what changed",
    "rounded=1;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacingLeft=8;spacingTop=4;fontSize=10;fillColor=#ffffff;strokeColor=#999999;dashed=1;")

# Entities row 1
trip = box(310, 90, 220, 300, entity("Trip", [
    "trip_id", "name", "organizer", "description / preferences", "age_group", "place_name",
    "+lat, lng", "+radius_km", "+date_from, date_to", "-dates",
    "+last_viewed_at (planner's 'since')", "+last_matched_at", "+archived",
    "-last_search_timestamp / last_api_request"]), ORANGE)
te = box(560, 90, 220, 230, entity("TripEvent (junction)", [
    "trip_id &nbsp;PK", "event_id &nbsp;PK", "rank", "+rank_reason",
    "+match_state (new|seen|changed|removed)", "+planner_status (none|shortlisted|dismissed)",
    "+first_matched_at, last_matched_at", "-status"]), GREEN)
ev = box(810, 90, 220, 330, entity("Event (the series / thing)", [
    "event_id", "name", "summary", "category", "tags",
    "+audience (family|adults|kids)", "+significance (1–3)",
    "+kind (single|recurring|run|season)", "+rule (RRULE) / season_months",
    "+venue, lat, lng, place", "+state (active|deactivated)", "+duplicate_of_id",
    "last_verified", "-start, end → Occurrence", "-last_changes → EventChange"]), YELLOW)
occ = box(1060, 90, 220, 230, entity("Occurrence", [
    "+occurrence_id", "+event_id", "+start, end",
    "+date_precision (exact|day|month|season)",
    "+status (scheduled|projected|postponed| rescheduled|cancelled)",
    "+previous_start", "+projected_from (prior years)"],
    "one row per dated instance, 24 months ahead"), BLUE)

# Entities row 2
src = box(310, 500, 220, 190, entity("Source", [
    "+source_id", "+name, url", "+kind (organiser|municipal| ticketing|aggregator)",
    "+trust_rank", "+fetch_policy (allow|deny|manual)", "+last_content_hash"]), BLUE)
obs = box(560, 500, 220, 220, entity("Observation", [
    "+observation_id", "+source_id, run_id", "+fetched_at, url",
    "+evidence_excerpt (verbatim)", "+extracted_json", "+extractor_version (model+prompt)", "+content_hash"],
    "immutable: what a source said, when"), BLUE)
es = box(810, 500, 220, 130, entity("EventSource (junction)", [
    "+event_id", "+observation_id", "+fields_backed"],
    "many sources back one event"), BLUE)
chg = box(1060, 500, 220, 170, entity("EventChange", [
    "+event_id, occurrence_id?", "+changed_at", "+field, old → new", "+observation_id (why)"],
    "append-only history → GetTripChanges"), BLUE)
run = box(310, 740, 220, 150, entity("Run", [
    "+run_id, area, started_at", "+pages fetched / skipped", "+events new / changed", "+tokens, cost_usd"],
    "observability + before/after comparison"), BLUE)

# ER edges
ER = "endArrow=ERmany;startArrow=ERmandOne;endFill=0;startFill=0;"
edge(trip, te, "1 : many", ER)
edge(ev, te, "1 : many", ER)
edge(ev, occ, "1 : many", ER)
edge(ev, es, "1 : many", ER)
edge(obs, es, "1 : many", ER)
edge(src, obs, "1 : many", ER)
edge(run, obs, "1 : many", ER + "exitX=1;exitY=0.5;entryX=0.5;entryY=1;")
edge(ev, chg, "1 : many", ER + "exitX=1;exitY=0.9;entryX=0.5;entryY=0;")

# Planner API edges (routed over the top of the store)
edge(planner, trip, "Create / Update trip", "exitX=1;exitY=0.25;entryX=0;entryY=0.35;")
edge(planner, te, "GetTripEvents / Changes", "exitX=0.5;exitY=0;entryX=0.5;entryY=0;dashed=0;", pts=[(140, 60), (670, 60)])
edge(planner, ev, "GetEventDetails / ListEvents", "exitX=0.25;exitY=0;entryX=0.5;entryY=0;", pts=[(80, 50), (920, 50)])

# API server
aapi = box(1585, 90, 145, 380, card([
    "POST /observations", "GET /review-queue", "PATCH /events/{id}",
    "GET /trip-events?needs_rank", "PUT /trip-events/{id}/rank", "GET /sources", "POST /runs",
    '<br><i><font color="#555555" style="font-size:9px">the only way agents touch data</font></i>'],
    "Agent API"), API)
merge = box(1345, 90, 215, 230, card([
    "1. Validate: dates parse, weekday matches, year sane",
    "2. Evidence check: excerpt really is on the page",
    "3. Dedupe: date + venue + fuzzy title",
    "4. Upsert Event + Occurrence, store Observation",
    "5. Log EventChange",
    "6. Low confidence / conflict → review queue"], "Merge"), CODE)
proj = box(1345, 345, 215, 120, card([
    "Expand rules &amp; prior years into Occurrences 24 months ahead",
    "status = projected until a source confirms"], "Projector"), CODE)
match = box(1345, 490, 215, 170, card([
    "distance(event, trip) ≤ radius_km",
    "AND occurrence overlaps trip dates",
    "→ upsert TripEvent: new / changed / removed",
    "Runs after every merge, and <b>instantly</b> on CreateTrip / UpdateTrip"], "Trip Matcher (SQL)"), CODE)
cov = box(1345, 690, 215, 110, card([
    "Union of active trips' circles → the places to crawl",
    "New trip outside coverage → on-demand run"], "Coverage areas (derived)"), CODE)

edge(aapi, merge, "all writes", "exitX=0;exitY=0.75;entryX=1;entryY=0.9;")
edge(merge, proj, "", "")
edge(proj, match, "", "")
edge(merge, occ, "writes", "exitX=0;exitY=0.85;entryX=1;entryY=0.85;")
edge(match, te, "", "exitX=0;exitY=0.3;entryX=0.5;entryY=1;", pts=[(1045, 531), (1045, 460), (670, 460)])
edge(trip, cov, "", "dashed=1;exitX=0;exitY=0.5;entryX=0.5;entryY=1;endArrow=open;", pts=[(300, 240), (300, 905), (1457, 905)])

# Pipeline
trig = box(1790, 90, 300, 100, card([
    "Weekly cron, once per coverage area",
    "+ on demand for an uncovered new trip",
    "Starts one Finder per allowed Source"], "Trigger"), CODE)
find = box(1790, 220, 300, 200, card([
    "One per source, run in parallel (Haiku)",
    "• Fetch page; skip if content hash unchanged",
    "• Extract events in schema + verbatim evidence",
    "• Honour fetch_policy (e.g. robots.txt opt-outs)",
    "• POST /observations — server decides new / update / duplicate"], "Event Finder"), AGENT)
rev = box(1790, 450, 300, 190, card([
    "Low volume (Sonnet)",
    "• GET /review-queue",
    "• Resolve duplicates &amp; source conflicts (precedence: organiser &gt; municipal &gt; ticketing &gt; aggregator)",
    "• Set audience / significance",
    "• PATCH — never delete, only deactivate"], "Event Reviewer"), AGENT)
tail = box(1790, 670, 300, 180, card([
    "• GET trip-events needing rank (trip or event changed)",
    "• Plain-code prefilter first: dates, distance, age",
    "• Rank vs trip description &amp; age group",
    "• PUT rank + rank_reason",
    "Cost ∝ changes, not trips × events"], "Trip Tailor"), AGENT)

edge(trig, find, "", "")
edge(find, aapi, "POST /observations", "exitX=0;exitY=0.5;entryX=1;entryY=0.45;")
edge(rev, aapi, "review-queue / PATCH", "exitX=0;exitY=0.3;entryX=1;entryY=0.8;")
edge(tail, aapi, "needs_rank / PUT rank", "exitX=0;exitY=0.3;entryX=1;entryY=0.95;", pts=[(1750, 724), (1750, 451)])

xml = ('<mxfile host="Claude"><diagram name="Event Feed v2"><mxGraphModel dx="1600" dy="900" grid="1" gridSize="10" '
       'guides="1" page="1" pageWidth="2140" pageHeight="940" math="0" shadow="0"><root><mxCell id="0"/>'
       '<mxCell id="1" parent="0"/>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>')
open(out, "w").write(xml)
print("wrote", out, len(cells), "cells")
