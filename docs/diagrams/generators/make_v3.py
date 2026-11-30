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

box(20, 0, 1000, 30, '<b style="font-size:18px">Event Feed — v3 (simplified)</b> <font color="#555555">&nbsp;green + = added vs your v1 &nbsp;·&nbsp; only verified, published events — no projection</font>',
    "text;html=1;align=left;verticalAlign=middle;")
box(290, 40, 760, 640, "Database (SQLite) — 6 tables", GROUP + "fillColor=none;strokeColor=#333333;verticalAlign=bottom;spacingBottom=6;")
box(1080, 40, 320, 640, "API server (FastAPI) — plain code", GROUP + "fillColor=#fafafa;strokeColor=#666666;")
box(1430, 40, 330, 640, "Agent pipeline (LLM) — weekly", GROUP + "fillColor=#fff5f5;strokeColor=#b85450;")

planner = box(20, 210, 240, 140, card("Planner API", [
    "CreateTrip", "UpdateTripDetails", "GetTripEvents <font color='#1a7f37'><b>(+ new / changed / removed flags)</b></font>", "GetEventDetails",
    "~for planners (web UI) and planning agents"]), API)

trip = box(310, 90, 220, 240, card("Trip", [
    "trip_id", "name", "organizer", "description / preferences", "age_group",
    "location name", "+lat, lng", "radius_km", "+date_from, date_to", "-dates",
    "+last_viewed_at", "-last_search_timestamp, last_api_request"]), ORANGE)
te = box(560, 90, 220, 160, card("TripEvent (junction)", [
    "trip_id &nbsp;PK", "event_id &nbsp;PK", "rank", "+rank_reason",
    "status: <b>new | seen | changed | removed</b>", "~one row per (trip, event) pair"]), GREEN)
ev = box(810, 90, 220, 310, card("Event", [
    "event_id", "name", "summary", "category", "tags (incl. audience)",
    "+kind: single | recurring | run | season", "start, end", "+recurrence (as the source states it, e.g. 'every Sat')",
    "+venue, lat, lng", "+status: unverified | active | cancelled | inactive",
    "last_verified", "-last_changes → EventChange",
    "~stored once, shared by every trip that matches it"]), YELLOW)
src = box(310, 470, 220, 150, card("Source", [
    "+source_id", "+name, url", "+region (e.g. Hermanus)", "+trust: organiser &gt; municipal &gt; ticketing",
    "+allowed (robots.txt)", "~the list of sites we read = our coverage"]), BLUE)
es = box(560, 470, 220, 170, card("EventSource (evidence)", [
    "+event_id", "+source_id", "+page_url", "+evidence_quote (verbatim)", "+read_at",
    "~proof: which site said this, in its own words"]), BLUE)
chg = box(810, 470, 220, 150, card("EventChange", [
    "+event_id", "+changed_at", "+field, old → new", "+source_id",
    "~history behind 'changed' flags"]), BLUE)

ER = "endArrow=ERmany;startArrow=ERmandOne;endFill=0;startFill=0;"
edge(trip, te, "1 : many", ER)
edge(ev, te, "1 : many", ER)
edge(ev, es, "1 : many", ER + "exitX=0.25;exitY=1;entryX=0.75;entryY=0;")
edge(src, es, "1 : many", ER)
edge(ev, chg, "1 : many", ER)

edge(planner, trip, "Create / Update", "exitX=1;exitY=0.3;entryX=0;entryY=0.5;")
edge(planner, te, "GetTripEvents", "exitX=0.5;exitY=0;entryX=0.5;entryY=0;", pts=[(140, 60), (670, 60)])
edge(planner, ev, "GetEventDetails", "exitX=0.2;exitY=0;entryX=0.5;entryY=0;", pts=[(68, 50), (920, 50)])

aapi = box(1100, 90, 280, 170, card("Agent API", [
    "GET /sources", "POST /events &nbsp;(with source + evidence quote)", "GET /events?status=unverified",
    "PATCH /events/{id}", "GET /trip-events?needs_rank", "PUT /trip-events/{id}/rank",
    "~the only way agents read or write data"]), API)
checks = box(1100, 290, 280, 170, card("Write checks (on POST / PATCH)", [
    "1. Evidence quote is really on the page", "2. Dates parse and are sane",
    "3. Same event already stored? → attach source, don't duplicate",
    "4. Field changed? → write EventChange", "~deterministic: no LLM"]), CODE)
match = box(1100, 490, 280, 160, card("Trip Matcher (one SQL query)", [
    "distance(event, trip) ≤ radius_km", "AND event dates overlap trip dates", "AND event status = active",
    "→ insert / update TripEvent rows", "~runs after each weekly run and on CreateTrip / UpdateTrip"]), CODE)
edge(aapi, checks, "", "")
edge(checks, match, "", "")
edge(checks, ev, "writes", "exitX=0;exitY=0.5;entryX=1;entryY=0.75;")
edge(match, te, "", "exitX=0;exitY=0.4;entryX=0.5;entryY=1;", pts=[(1065, 554), (1065, 440), (670, 440)])

trig = box(1450, 90, 290, 70, card("Weekly trigger", ["One Finder per allowed Source"]), CODE)
find = box(1450, 190, 290, 150, card("Event Finder", [
    "• Read the source's page", "• Extract live events + verbatim evidence quote",
    "• POST /events → stored as unverified", "~cheap model; skip page if unchanged"]), AGENT)
rev = box(1450, 370, 290, 140, card("Event Reviewer", [
    "• Take unverified events", "• Check against source; resolve duplicates / conflicts",
    "• PATCH → active, cancelled or inactive", "~never delete — deactivate + log"]), AGENT)
tail = box(1450, 540, 290, 120, card("Trip Tailor", [
    "• Rank only new / changed TripEvents", "• Against trip description + age group",
    "• PUT rank + reason"]), AGENT)
edge(trig, find, "", "")
edge(find, aapi, "POST /events", "exitX=0;exitY=0.4;entryX=1;entryY=0.35;")
edge(rev, aapi, "GET unverified / PATCH", "exitX=0;exitY=0.3;entryX=1;entryY=0.7;", pts=[(1415, 412), (1415, 209)])
edge(tail, aapi, "needs_rank / PUT", "exitX=0;exitY=0.3;entryX=1;entryY=0.92;", pts=[(1400, 576), (1400, 246)])

box(20, 400, 240, 150, "<b>Removed vs v2</b><br>• Projector (no anticipated events)<br>• Occurrence table → start/end on Event<br>• Observation → EventSource (evidence)<br>• Run table → plain run log file<br>• Coverage areas → the Source list<br>• Extra endpoints (changes, list, archive)",
    NOTE + "dashed=1;")
box(20, 570, 240, 110, "<b>Legend</b><br>■ orange/green/yellow — your v1 entities<br>■ blue — new tables<br>■ grey — plain code &nbsp;■ purple — LLM agent",
    NOTE)

xml = ('<mxfile host="Claude"><diagram name="Event Feed v3"><mxGraphModel dx="1600" dy="900" grid="1" gridSize="10" '
       'guides="1" page="1" pageWidth="1780" pageHeight="700" math="0" shadow="0"><root><mxCell id="0"/>'
       '<mxCell id="1" parent="0"/>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>')
open(out, "w").write(xml); print("wrote", out)
