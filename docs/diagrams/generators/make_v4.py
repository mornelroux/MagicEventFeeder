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


box(20, 0, 1200, 30, '<b style="font-size:18px">Event Feed — v4 (trip-driven)</b> <font color="#555555">&nbsp;trips create demand · areas do the work · store only events that match a trip · sources ranked, not approved</font>',
    "text;html=1;align=left;verticalAlign=middle;")
box(290, 40, 760, 840, "Database (SQLite) — 7 tables", GROUP + "fillColor=none;strokeColor=#333333;verticalAlign=bottom;spacingBottom=6;")
box(1080, 40, 320, 840, "API server (FastAPI) — plain code", GROUP + "fillColor=#fafafa;strokeColor=#666666;")
box(1430, 40, 350, 840, "Agent pipeline (LLM)", GROUP + "fillColor=#fff5f5;strokeColor=#b85450;")

planner = box(20, 200, 240, 170, card("Planner API", [
    "CreateTrip <font color='#1a7f37'><b>(one location + radius + dates → returns coverage status)</b></font>",
    "UpdateTripDetails", "GetTripEvents <font color='#1a7f37'><b>(+ flags, + confidence band)</b></font>",
    "GetEventDetails <font color='#1a7f37'><b>(+ sources and their scores)</b></font>",
    "~for planners (web UI) and planning agents"]), API)

trip = box(310, 90, 220, 230, card("Trip", [
    "trip_id", "name", "organizer", "description / preferences", "age_group",
    "location name, +lat, lng", "radius_km", "+date_from, date_to",
    "+area_id", "+last_viewed_at", "~one location per trip (no multi-stop)"]), ORANGE)
te = box(560, 90, 220, 150, card("TripEvent (junction)", [
    "trip_id &nbsp;PK", "event_id &nbsp;PK", "rank", "+rank_reason",
    "status: <b>new | seen | changed | removed</b>"]), GREEN)
ev = box(810, 90, 220, 300, card("Event", [
    "event_id", "name", "summary", "category", "tags (incl. audience)",
    "+kind: single | recurring | run | season", "start, end", "+recurrence (as the source states it)",
    "+venue, lat, lng, location_precision", "+area_id",
    "+confidence (0–100) + band", "+status: unverified | active | cancelled | inactive",
    "last_verified", "~stored only if it matches ≥ 1 trip"]), YELLOW)
area = box(310, 380, 220, 200, card("Area", [
    "+area_id, name", "+lat, lng, radius_km", "+status: pending | active | dormant",
    "+last_scouted_at",
    "~created by the first trip it covers", "~window = its trips' date ranges (derived, not stored)",
    "~dormant when its last trip ends"]), BLUE)
es = box(560, 450, 220, 150, card("EventSource (evidence)", [
    "+event_id", "+source_id", "+page_url", "+evidence_quote (verbatim)", "+read_at"]), BLUE)
chg = box(810, 450, 220, 140, card("EventChange", [
    "+event_id", "+changed_at", "+field, old → new", "+source_id"]), BLUE)
src = box(310, 630, 220, 210, card("Source", [
    "+source_id, name, url", "+area_id <i>or</i> scope = national (+ search url)",
    "+kind: organiser | official | venue | ticketing | media | aggregator",
    "+trust_score (0–100) + band", "+score_breakdown (per check)",
    "+excluded (robots.txt / terms only)", "~used regardless of score; score carries to events"]), BLUE)

ER = "endArrow=ERmany;startArrow=ERmandOne;endFill=0;startFill=0;"
edge(trip, te, "1 : many", ER)
edge(ev, te, "1 : many", ER)
edge(area, trip, "1 : many", ER + "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
edge(area, src, "1 : many", ER + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
edge(ev, es, "1 : many", ER + "exitX=0.25;exitY=1;entryX=0.75;entryY=0;")
edge(src, es, "1 : many", ER + "exitX=1;exitY=0.3;entryX=0.5;entryY=1;")
edge(ev, chg, "1 : many", ER)

edge(planner, trip, "Create / Update", "exitX=1;exitY=0.3;entryX=0;entryY=0.5;")
edge(planner, te, "GetTripEvents", "exitX=0.5;exitY=0;entryX=0.5;entryY=0;", pts=[(140, 60), (670, 60)])
edge(planner, ev, "GetEventDetails", "exitX=0.2;exitY=0;entryX=0.5;entryY=0;", pts=[(68, 50), (920, 50)])

aapi = box(1100, 90, 280, 160, card("Agent API", [
    "GET /areas?status=pending", "GET /areas/{id}/windows &nbsp;(trip date ranges)",
    "GET, POST /sources &nbsp;(+ trust evidence)", "POST /events &nbsp;(+ source + quote)",
    "GET /events?status=unverified · PATCH /events/{id}",
    "GET /trip-events?needs_rank · PUT rank", "~the only way agents touch data"]), API)
cov = box(1100, 270, 280, 110, card("Coverage check (on CreateTrip)", [
    "Active Area covers the trip circle? → reuse it, match now",
    "Otherwise → new Area (pending) → Source Scout",
    "Returns coverage: ready | pending"]), CODE)
checks = box(1100, 400, 280, 170, card("Write checks (on POST / PATCH)", [
    "1. Evidence quote is on the page; dates valid",
    "2. <b>Keep only if it matches ≥ 1 trip in the area</b> (inside trip radius AND overlaps trip dates) — gaps between trips are dropped",
    "3. Duplicate? → attach source, don't copy",
    "4. Changed? → EventChange", "5. confidence = f(source scores, agreement)"]), CODE)
score = box(1100, 590, 280, 110, card("Source scoring", [
    "trust_score = authority + freshness + corroboration + extraction quality",
    "Recomputed weekly from how often its events are confirmed or contradicted"]), CODE)
match = box(1100, 720, 280, 140, card("Trip Matcher (one SQL query)", [
    "distance(event, trip) ≤ radius_km", "AND event dates overlap trip dates", "AND status = active",
    "→ insert / update TripEvent", "~after each run and on Create / UpdateTrip"]), CODE)
edge(aapi, cov, "", "")
edge(cov, checks, "", "")
edge(checks, score, "", "")
edge(score, match, "", "")
edge(checks, ev, "writes", "exitX=0;exitY=0.3;entryX=1;entryY=0.8;")
edge(match, te, "", "exitX=0;exitY=0.4;entryX=0.5;entryY=1;", pts=[(1060, 776), (1060, 420), (670, 420)])
edge(cov, area, "", "exitX=0;exitY=0.8;entryX=1;entryY=0.25;dashed=1;", pts=[(1050, 358), (1050, 430)])

trig = box(1450, 90, 310, 80, card("Triggers", ["New pending Area → Scout, then Finder", "Weekly → Finder for <b>active</b> areas only"]), CODE)
scout = box(1450, 190, 310, 170, card("Source Scout  <font color='#1a7f37'><b>(new · uses source-trust skill)</b></font>", [
    "• Find candidate sources for the area (web search)", "• Reuse national sources (Quicket, SANParks, tourism boards)",
    "• Collect evidence per check: authority, freshness, corroboration, robots.txt",
    "• POST /sources — code computes the score", "~searches with location + dates only, never traveller data"]), AGENT)
find = box(1450, 380, 310, 150, card("Event Finder", [
    "• Per source, per active area", "• Look only inside the area's trip date windows",
    "• Extract events + verbatim quote → POST /events", "~cheap model; skip page if unchanged"]), AGENT)
rev = box(1450, 550, 310, 130, card("Event Reviewer", [
    "• Unverified events: check against source", "• Resolve duplicates / conflicts",
    "• PATCH → active, cancelled or inactive"]), AGENT)
tail = box(1450, 700, 310, 120, card("Trip Tailor", [
    "• Rank only new / changed TripEvents", "• Against trip description + age group", "• PUT rank + reason"]), AGENT)
edge(trig, scout, "", "")
edge(scout, find, "", "")
edge(scout, aapi, "POST /sources", "exitX=0;exitY=0.3;entryX=1;entryY=0.3;", pts=[(1420, 241), (1420, 138)])
edge(find, aapi, "POST /events", "exitX=0;exitY=0.3;entryX=1;entryY=0.55;", pts=[(1410, 425), (1410, 178)])
edge(rev, aapi, "unverified / PATCH", "exitX=0;exitY=0.3;entryX=1;entryY=0.75;", pts=[(1400, 589), (1400, 210)])
edge(tail, aapi, "needs_rank / PUT", "exitX=0;exitY=0.3;entryX=1;entryY=0.92;", pts=[(1390, 736), (1390, 237)])

box(20, 400, 240, 230, "<b>Confidence bands</b><br><b>80–100</b> Very likely<br><b>60–79</b> &nbsp;Likely<br><b>40–59</b> &nbsp;Uncertain<br><b>0–39</b> &nbsp;&nbsp;&nbsp;Unlikely<br><br><b>Source score (0–100)</b><br>Authority ≤ 40 · Freshness ≤ 20<br>Corroboration ≤ 25 · Extraction ≤ 15<br><br><b>Event confidence</b><br>best source score, +10 if a second independent source agrees, −20 if sources conflict",
    NOTE)
box(20, 650, 240, 110, "<b>Legend</b><br>■ orange/green/yellow — your v1 entities<br>■ blue — new tables<br>■ grey — plain code &nbsp;■ purple — LLM agent<br><font color='#1a7f37'><b>+</b></font> = added vs your v1",
    NOTE)
xml = ('<mxfile host="Claude"><diagram name="Event Feed v4"><mxGraphModel dx="1600" dy="900" grid="1" gridSize="10" '
       'guides="1" page="1" pageWidth="1800" pageHeight="900" math="0" shadow="0"><root><mxCell id="0"/>'
       '<mxCell id="1" parent="0"/>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>')
open(out, "w").write(xml); print("wrote", out)
