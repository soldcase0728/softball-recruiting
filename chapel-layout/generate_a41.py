"""
Sheet A-4.1 — Maximum Assembly Layout, Option A
Shrine Chapel of Our Lady of Orchard Lake.

REV 1: pew product specified as Sauder Worship Seating Radiance Curved Pew,
model 4192 (All-Wood). Layout mode: longitudinal-curved — Rozycki's
nave-to-sanctuary axis preserved; pews drawn as concentric arcs about a
virtual apex on the chapel axis, well north of the altar. The virtual-apex
distance is large enough that arc length stays within ~0.5% of the
equivalent chord, so the per-pew seating counts (12 inner / 6 outer) and
the 864 total carry over from the straight-bank approximation. Sauder
performs the binding takeoff (apex location, per-arc seat counts, custom
radii) before the sheet is issued.

Working draft generator. Emits:
  - A-4.1.svg  (ARCH D, 36" x 24", 1/8" = 1'-0")
  - A-4.1.dxf  (model-space in feet, AutoCAD R2010)

Coordinate system: SVG units = feet. North is +Y (up on page). Sanctuary
is at the top of the sheet; narthex is at the bottom.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

import ezdxf

# ---------------------------------------------------------------------------
# Sheet + scale
# ---------------------------------------------------------------------------
SHEET_W_IN = 36.0   # ARCH D landscape
SHEET_H_IN = 24.0
SCALE_IN_PER_FT = 1.0 / 8.0   # 1/8" = 1'-0"
FT_PER_IN = 1.0 / SCALE_IN_PER_FT     # 8 ft per inch
SHEET_W_FT = SHEET_W_IN * FT_PER_IN   # 288 ft of drawing-units across page
SHEET_H_FT = SHEET_H_IN * FT_PER_IN   # 192 ft of drawing-units down page

# ---------------------------------------------------------------------------
# Chapel base architecture (from Rozycki A-4, 8-21-1961)
# ---------------------------------------------------------------------------
CHAPEL_W = 100.0   # E-W
CHAPEL_L = 140.0   # N-S

# Origin of chapel SW corner on sheet (so chapel is left-of-center, leaving
# the right ~80 ft of sheet for capacity table, notes, title block).
OX = 15.0          # x of chapel west wall
OY = 25.0          # y of chapel south wall (narthex side)

# Internal subdivisions (N-S):
NARTHEX_DEPTH = 14.0
SANCTUARY_DEPTH = 22.0
# y values (remember +Y = north / up):
SOUTH_WALL_Y = OY
NARTHEX_NORTH_Y = OY + NARTHEX_DEPTH                    # narthex/nave line
SANCTUARY_SOUTH_Y = OY + CHAPEL_L - SANCTUARY_DEPTH     # sanctuary boundary
NORTH_WALL_Y = OY + CHAPEL_L

# Cross-aisle widths in nave:
REAR_XAISLE = 6.0   # at narthex
FRONT_XAISLE = 6.0  # at sanctuary boundary (also overflow zone depth)

# E-W bay subdivisions (sums to 100):
#   margin | outer pew | aisle | inner pew | C-aisle | inner pew | aisle | outer pew | margin
W_MARGIN = 13.75
W_OUTER_PEW = 9.75
W_AISLE = 4.0
W_INNER_PEW = 19.5
W_CENTER_AISLE = 6.0
assert abs(2 * (W_MARGIN + W_OUTER_PEW + W_AISLE + W_INNER_PEW) + W_CENTER_AISLE - CHAPEL_W) < 1e-6

# Pew configuration
INNER_PEW_COUNT = 23
OUTER_PEW_COUNT = 20
PEW_ROW_PITCH = 2.75   # 2'-9" back-to-back
PEW_DEPTH = 1.5        # seat + back footprint
INNER_PEW_STUDENTS = 12
OUTER_PEW_STUDENTS = 6

# Overflow zones (flanking sanctuary, on the nave side of the boundary)
OVERFLOW_LEN = 18.0
OVERFLOW_DEPTH = 6.0   # = FRONT_XAISLE
OVERFLOW_CAP = 36

# Radiance virtual-apex (longitudinal-curved layout, gentle radii)
# Apex sits on the chapel axis, far north of the building. The exact
# distance is set by Sauder during takeoff; this value yields visible
# curvature with arcs ≤ 0.5% longer than the equivalent chord.
APEX_X = 65.0                    # chapel longitudinal axis (= OX + CHAPEL_W/2)
APEX_OFFSET_N = 235.0            # ft north of north wall
APEX_Y = 25.0 + 140.0 + APEX_OFFSET_N   # = NORTH_WALL_Y + APEX_OFFSET_N

# Pew model spec (Sauder Worship Seating)
PEW_MODEL = "Radiance 4192 (All-Wood)"
PEW_VENDOR = "Sauder Worship Seating — Archbold, OH — 800.537.1530"

# ---------------------------------------------------------------------------
# Derived band x-coordinates (left = west)
# ---------------------------------------------------------------------------
WEST_WALL_X = OX
EAST_WALL_X = OX + CHAPEL_W

x = WEST_WALL_X
W_MARGIN_X0 = x;            x += W_MARGIN
W_OUTER_PEW_X0 = x;         x += W_OUTER_PEW
W_OUTER_AISLE_X0 = x;       x += W_AISLE
W_INNER_PEW_X0 = x;         x += W_INNER_PEW
W_INNER_AISLE_X0 = x;       x += W_CENTER_AISLE  # center aisle
E_INNER_PEW_X0 = x;         x += W_INNER_PEW
E_OUTER_AISLE_X0 = x;       x += W_AISLE
E_OUTER_PEW_X0 = x;         x += W_OUTER_PEW
E_MARGIN_X0 = x;            x += W_MARGIN
assert abs(x - EAST_WALL_X) < 1e-6

# Pew bank y range (between the two cross-aisles)
PEW_Y_NORTH = SANCTUARY_SOUTH_Y - FRONT_XAISLE   # north edge of pew banks
INNER_PEW_LEN = INNER_PEW_COUNT * PEW_ROW_PITCH  # 63.25 ft
OUTER_PEW_LEN = OUTER_PEW_COUNT * PEW_ROW_PITCH  # 55.00 ft
# Anchor north ends of all four banks at PEW_Y_NORTH; outer banks end short of
# the rear cross-aisle (extra clearance is fine).
INNER_PEW_Y_SOUTH = PEW_Y_NORTH - INNER_PEW_LEN
OUTER_PEW_Y_SOUTH = PEW_Y_NORTH - OUTER_PEW_LEN

# Sanity-check: pew banks fit between cross-aisles
assert INNER_PEW_Y_SOUTH >= NARTHEX_NORTH_Y + REAR_XAISLE - 1e-6, "inner pews collide with rear cross-aisle"


# ---------------------------------------------------------------------------
# SVG writer
# ---------------------------------------------------------------------------
@dataclass
class Svg:
    width_in: float
    height_in: float
    view_w_ft: float
    view_h_ft: float
    parts: list

    def __init__(self, w_in, h_in, view_w_ft, view_h_ft):
        self.width_in = w_in
        self.height_in = h_in
        self.view_w_ft = view_w_ft
        self.view_h_ft = view_h_ft
        self.parts = []

    # In SVG, +y is down. We want +y = north = up, so flip via viewBox.
    def _y(self, y_ft: float) -> float:
        return self.view_h_ft - y_ft

    def line(self, x1, y1, x2, y2, stroke="#000", width=0.18, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<line x1="{x1:.3f}" y1="{self._y(y1):.3f}" '
            f'x2="{x2:.3f}" y2="{self._y(y2):.3f}" '
            f'stroke="{stroke}" stroke-width="{width}" fill="none"{d} />'
        )

    def rect(self, x, y, w, h, stroke="#000", width=0.18, fill="none", dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<rect x="{x:.3f}" y="{self._y(y + h):.3f}" '
            f'width="{w:.3f}" height="{h:.3f}" '
            f'stroke="{stroke}" stroke-width="{width}" fill="{fill}"{d} />'
        )

    def text(self, x, y, s, size=1.2, anchor="start", color="#000", weight="normal", angle=0):
        rot = f' transform="rotate({angle} {x:.3f} {self._y(y):.3f})"' if angle else ""
        self.parts.append(
            f'<text x="{x:.3f}" y="{self._y(y):.3f}" '
            f'font-family="Helvetica, Arial, sans-serif" font-size="{size}" '
            f'fill="{color}" text-anchor="{anchor}" font-weight="{weight}"{rot}>{s}</text>'
        )

    def arc_pew(self, apex_x, apex_y, r, depth, theta_lo, theta_hi,
                stroke="#000", width=0.35, fill="#f4f1ea"):
        # Annular sector pew in chapel coords (+y north). theta is measured
        # from the south-pointing direction at the apex, positive east.
        sl, cl = math.sin(theta_lo), math.cos(theta_lo)
        sh, ch = math.sin(theta_hi), math.cos(theta_hi)
        p0 = (apex_x + r * sl, apex_y - r * cl)
        p1 = (apex_x + r * sh, apex_y - r * ch)
        p2 = (apex_x + (r + depth) * sh, apex_y - (r + depth) * ch)
        p3 = (apex_x + (r + depth) * sl, apex_y - (r + depth) * cl)
        d = (
            f"M {p0[0]:.3f},{self._y(p0[1]):.3f} "
            f"A {r:.3f},{r:.3f} 0 0 1 {p1[0]:.3f},{self._y(p1[1]):.3f} "
            f"L {p2[0]:.3f},{self._y(p2[1]):.3f} "
            f"A {r+depth:.3f},{r+depth:.3f} 0 0 0 {p3[0]:.3f},{self._y(p3[1]):.3f} Z"
        )
        self.parts.append(
            f'<path d="{d}" stroke="{stroke}" stroke-width="{width}" fill="{fill}"/>'
        )

    def radial_line(self, apex_x, apex_y, r0, r1, theta,
                    stroke="#000", width=0.18, dash=None):
        s, c = math.sin(theta), math.cos(theta)
        x0, y0 = apex_x + r0 * s, apex_y - r0 * c
        x1, y1 = apex_x + r1 * s, apex_y - r1 * c
        self.line(x0, y0, x1, y1, stroke=stroke, width=width, dash=dash)

    def polyline(self, pts, stroke="#000", width=0.18, fill="none", dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        s = " ".join(f"{p[0]:.3f},{self._y(p[1]):.3f}" for p in pts)
        self.parts.append(
            f'<polyline points="{s}" stroke="{stroke}" stroke-width="{width}" fill="{fill}"{d} />'
        )

    def hatch_rect(self, x, y, w, h, spacing=1.0, stroke="#666", width=0.1):
        # 45-degree cross-hatch inside rectangle
        self.parts.append(f'<g clip-path="url(#clip_{id(self)}_{len(self.parts)})">')
        # easier: just emit two sets of diagonals clipped by overdraw within rect
        # Use SVG clip path:
        cid = f"clip_{abs(hash((x,y,w,h)))%10**8}"
        self.parts[-1] = (
            f'<clipPath id="{cid}">'
            f'<rect x="{x:.3f}" y="{self._y(y + h):.3f}" '
            f'width="{w:.3f}" height="{h:.3f}" /></clipPath>'
            f'<g clip-path="url(#{cid})">'
        )
        diag = max(w, h) * 2
        # NE-SW diagonals (in real coords; we flip via _y per line)
        steps = int(diag / spacing) + 4
        for i in range(-steps, steps):
            x0 = x + i * spacing
            self.line(x0, y, x0 + diag, y + diag, stroke=stroke, width=width)
            self.line(x0, y + h, x0 + diag, y + h - diag, stroke=stroke, width=width)
        self.parts.append("</g>")

    def render(self) -> str:
        body = "\n".join(self.parts)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{self.width_in}in" height="{self.height_in}in" '
            f'viewBox="0 0 {self.view_w_ft} {self.view_h_ft}">\n'
            f'<rect x="0" y="0" width="{self.view_w_ft}" height="{self.view_h_ft}" '
            f'fill="#ffffff" stroke="none"/>\n'
            f'{body}\n</svg>\n'
        )


# ---------------------------------------------------------------------------
# Build the drawing
# ---------------------------------------------------------------------------
def draw_plan(svg: Svg, dxf):
    msp = dxf.modelspace()

    def dxf_line(p1, p2, layer):
        msp.add_line(p1, p2, dxfattribs={"layer": layer})

    def dxf_rect(x, y, w, h, layer):
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": layer})

    def dxf_text(x, y, s, h, layer, align="LEFT"):
        t = msp.add_text(s, dxfattribs={"layer": layer, "height": h})
        t.set_placement((x, y), align=ezdxf.enums.TextEntityAlignment.LEFT
                        if align == "LEFT" else ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)

    HEAVY = 0.50
    MED = 0.35
    LIGHT = 0.18
    DASH = "0.6,0.4"

    # --- Sheet border + title block frame ---
    svg.rect(0.5, 0.5, SHEET_W_FT - 1.0, SHEET_H_FT - 1.0, width=HEAVY)
    # Inner trim line:
    svg.rect(1.2, 1.2, SHEET_W_FT - 2.4, SHEET_H_FT - 2.4, width=LIGHT, stroke="#888")

    # ----------------------------------------------------------------------
    # Chapel shell
    # ----------------------------------------------------------------------
    svg.rect(WEST_WALL_X, SOUTH_WALL_Y, CHAPEL_W, CHAPEL_L, width=HEAVY)
    dxf_rect(WEST_WALL_X, SOUTH_WALL_Y, CHAPEL_W, CHAPEL_L, "A-WALL")

    # Narthex / nave demarcation
    svg.line(WEST_WALL_X, NARTHEX_NORTH_Y, EAST_WALL_X, NARTHEX_NORTH_Y, width=MED)
    dxf_line((WEST_WALL_X, NARTHEX_NORTH_Y), (EAST_WALL_X, NARTHEX_NORTH_Y), "A-WALL-INT")

    # Sanctuary boundary (field stone wall / wood screen line) — medium
    svg.line(WEST_WALL_X, SANCTUARY_SOUTH_Y, EAST_WALL_X, SANCTUARY_SOUTH_Y, width=MED)
    dxf_line((WEST_WALL_X, SANCTUARY_SOUTH_Y), (EAST_WALL_X, SANCTUARY_SOUTH_Y), "A-WALL-INT")

    # Predella (raised step inside sanctuary, ~1' in from north wall, 18' long)
    pred_y = SANCTUARY_SOUTH_Y + SANCTUARY_DEPTH * 0.55
    pred_x = OX + CHAPEL_W / 2 - 9.0
    svg.rect(pred_x, pred_y, 18.0, 4.0, width=MED, stroke="#444")
    dxf_rect(pred_x, pred_y, 18.0, 4.0, "A-FLOR")
    svg.text(pred_x + 9.0, pred_y + 2.0, "PREDELLA  EL 104'-6\"", size=1.0, anchor="middle", color="#444")

    # Altar (3' x 6' centered on predella, slightly forward)
    svg.rect(OX + CHAPEL_W / 2 - 3.0, pred_y + 0.5, 6.0, 3.0, width=MED, fill="#eee")
    svg.text(OX + CHAPEL_W / 2, pred_y + 2.0, "ALTAR", size=0.9, anchor="middle")

    # Zone labels
    svg.text(OX + CHAPEL_W / 2, SOUTH_WALL_Y + 4.0, "NARTHEX  #1  EL 100'-0\"",
             size=1.4, anchor="middle", weight="bold")
    svg.text(OX + CHAPEL_W / 2, SANCTUARY_SOUTH_Y + SANCTUARY_DEPTH - 2.0,
             "SANCTUARY  #6  EL 103'-0\"", size=1.4, anchor="middle", weight="bold")
    svg.text(OX + 2.0, NARTHEX_NORTH_Y + 4.0, "NAVE  #5  EL 102'-0\"",
             size=1.4, anchor="start", weight="bold")

    # ----------------------------------------------------------------------
    # Pew banks — concentric arcs about virtual apex (Radiance geometry)
    # ----------------------------------------------------------------------
    # Innermost pew front-edge radius (= apex-to-PEW_Y_NORTH)
    R_FRONT = APEX_Y - PEW_Y_NORTH
    # Angular widths set so chord at R_FRONT matches the straight-bank
    # allocations (chord ~ R·sin θ ≈ R·θ at these small angles).
    TH_C_HALF = (W_CENTER_AISLE / 2) / R_FRONT
    TH_INNER = W_INNER_PEW / R_FRONT
    TH_AISLE = W_AISLE / R_FRONT
    TH_OUTER = W_OUTER_PEW / R_FRONT
    # East-side bank angular ranges (positive theta); west side mirrors.
    E_INNER = (TH_C_HALF, TH_C_HALF + TH_INNER)
    E_OUTER_AIS = (E_INNER[1], E_INNER[1] + TH_AISLE)
    E_OUTER = (E_OUTER_AIS[1], E_OUTER_AIS[1] + TH_OUTER)
    W_INNER = (-E_INNER[1], -E_INNER[0])
    W_OUTER_AIS = (-E_OUTER_AIS[1], -E_OUTER_AIS[0])
    W_OUTER_RNG = (-E_OUTER[1], -E_OUTER[0])

    def dxf_arc_pew(r, depth, t_lo, t_hi):
        msp.add_arc((APEX_X, APEX_Y), r,
                    start_angle=math.degrees(-math.pi/2 + t_lo),
                    end_angle=math.degrees(-math.pi/2 + t_hi),
                    dxfattribs={"layer": "A-FURN-PEWS"})
        msp.add_arc((APEX_X, APEX_Y), r + depth,
                    start_angle=math.degrees(-math.pi/2 + t_lo),
                    end_angle=math.degrees(-math.pi/2 + t_hi),
                    dxfattribs={"layer": "A-FURN-PEWS"})
        for t in (t_lo, t_hi):
            s, c = math.sin(t), math.cos(t)
            p0 = (APEX_X + r * s, APEX_Y - r * c)
            p1 = (APEX_X + (r + depth) * s, APEX_Y - (r + depth) * c)
            msp.add_line(p0, p1, dxfattribs={"layer": "A-FURN-PEWS"})

    def draw_arc_bank(t_lo, t_hi, count, students, label_pos="mid"):
        for i in range(count):
            r = R_FRONT + i * PEW_ROW_PITCH
            svg.arc_pew(APEX_X, APEX_Y, r, PEW_DEPTH, t_lo, t_hi,
                        stroke="#000", width=MED, fill="#f4f1ea")
            dxf_arc_pew(r, PEW_DEPTH, t_lo, t_hi)
        # Bank label placed at the bank's mid radius / mid angle
        r_mid = R_FRONT + count * PEW_ROW_PITCH / 2
        t_mid = (t_lo + t_hi) / 2
        lx = APEX_X + r_mid * math.sin(t_mid)
        ly = APEX_Y - r_mid * math.cos(t_mid)
        # Rotate label tangent to the arc
        tangent_deg = math.degrees(t_mid)  # near-vertical at small theta
        svg.text(lx, ly, f"{count} × {students} = {count*students}",
                 size=0.9, anchor="middle", color="#444",
                 angle=-90 + tangent_deg)

    draw_arc_bank(*W_INNER, INNER_PEW_COUNT, INNER_PEW_STUDENTS)
    draw_arc_bank(*E_INNER, INNER_PEW_COUNT, INNER_PEW_STUDENTS)
    draw_arc_bank(*W_OUTER_RNG, OUTER_PEW_COUNT, OUTER_PEW_STUDENTS)
    draw_arc_bank(*E_OUTER, OUTER_PEW_COUNT, OUTER_PEW_STUDENTS)

    # Apex callout (apex is far north of sheet; show direction + note)
    svg.text(APEX_X, NORTH_WALL_Y + 8.0,
             "↑  CONCENTRIC RADII TO VIRTUAL APEX  ↑",
             size=0.85, anchor="middle", color="#555")
    svg.text(APEX_X, NORTH_WALL_Y + 6.5,
             f"Apex on axis, {APEX_OFFSET_N:.0f}'-0\" N of north wall  (per Sauder takeoff)",
             size=0.75, anchor="middle", color="#555")

    # ----------------------------------------------------------------------
    # Aisle labels
    # ----------------------------------------------------------------------
    aisle_mid_y = (PEW_Y_NORTH + INNER_PEW_Y_SOUTH) / 2
    svg.text(W_INNER_AISLE_X0 + W_CENTER_AISLE / 2, aisle_mid_y,
             "CENTER AISLE 6'-0\" — EGRESS / DO NOT OCCUPY",
             size=0.9, anchor="middle", color="#a00", angle=-90, weight="bold")
    svg.text(W_OUTER_AISLE_X0 + W_AISLE / 2, aisle_mid_y, "AISLE 4'-0\"",
             size=0.8, anchor="middle", angle=-90, color="#444")
    svg.text(E_OUTER_AISLE_X0 + W_AISLE / 2, aisle_mid_y, "AISLE 4'-0\"",
             size=0.8, anchor="middle", angle=-90, color="#444")

    # Front cross-aisle + rear cross-aisle labels
    svg.text(OX + CHAPEL_W / 2, SANCTUARY_SOUTH_Y - FRONT_XAISLE / 2,
             "FRONT CROSS-AISLE 6'-0\"  (Communion / Processional)",
             size=0.9, anchor="middle", color="#444")
    svg.text(OX + CHAPEL_W / 2, NARTHEX_NORTH_Y + REAR_XAISLE / 2,
             "REAR CROSS-AISLE 6'-0\"  (Primary Egress)",
             size=0.9, anchor="middle", color="#444")

    # ----------------------------------------------------------------------
    # Overflow zones A (west) and B (east) — flanking sanctuary
    # ----------------------------------------------------------------------
    overflow_y = SANCTUARY_SOUTH_Y - OVERFLOW_DEPTH
    # West zone
    zoneA_x = W_MARGIN_X0
    svg.rect(zoneA_x, overflow_y, OVERFLOW_LEN, OVERFLOW_DEPTH,
             width=MED, stroke="#a00", dash=DASH, fill="#fff5f0")
    svg.hatch_rect(zoneA_x, overflow_y, OVERFLOW_LEN, OVERFLOW_DEPTH,
                   spacing=1.2, stroke="#c66", width=0.08)
    dxf_rect(zoneA_x, overflow_y, OVERFLOW_LEN, OVERFLOW_DEPTH, "A-OCCP-OVERFLOW")

    svg.text(zoneA_x + OVERFLOW_LEN / 2, overflow_y + OVERFLOW_DEPTH - 1.2,
             "OVERFLOW ZONE A", size=1.0, anchor="middle", weight="bold", color="#a00")
    svg.text(zoneA_x + OVERFLOW_LEN / 2, overflow_y + OVERFLOW_DEPTH - 2.5,
             "36 STANDING (3 × 12)", size=0.85, anchor="middle", color="#a00")
    svg.text(zoneA_x + OVERFLOW_LEN / 2, overflow_y + 1.0,
             "MORNING PRAYER ONLY — DO NOT ENTER SANCTUARY",
             size=0.7, anchor="middle", color="#a00")

    # East zone (mirror)
    zoneB_x = EAST_WALL_X - W_MARGIN - OVERFLOW_LEN
    svg.rect(zoneB_x, overflow_y, OVERFLOW_LEN, OVERFLOW_DEPTH,
             width=MED, stroke="#a00", dash=DASH, fill="#fff5f0")
    svg.hatch_rect(zoneB_x, overflow_y, OVERFLOW_LEN, OVERFLOW_DEPTH,
                   spacing=1.2, stroke="#c66", width=0.08)
    dxf_rect(zoneB_x, overflow_y, OVERFLOW_LEN, OVERFLOW_DEPTH, "A-OCCP-OVERFLOW")

    svg.text(zoneB_x + OVERFLOW_LEN / 2, overflow_y + OVERFLOW_DEPTH - 1.2,
             "OVERFLOW ZONE B", size=1.0, anchor="middle", weight="bold", color="#a00")
    svg.text(zoneB_x + OVERFLOW_LEN / 2, overflow_y + OVERFLOW_DEPTH - 2.5,
             "36 STANDING (3 × 12)", size=0.85, anchor="middle", color="#a00")
    svg.text(zoneB_x + OVERFLOW_LEN / 2, overflow_y + 1.0,
             "MORNING PRAYER ONLY — DO NOT ENTER SANCTUARY",
             size=0.7, anchor="middle", color="#a00")

    # ----------------------------------------------------------------------
    # Side chapel margins (label only; show as light hatched bands)
    # ----------------------------------------------------------------------
    for x0 in (W_MARGIN_X0, E_MARGIN_X0):
        # Show only south of overflow zone to avoid clashing
        band_y0 = NARTHEX_NORTH_Y
        band_h = (overflow_y - band_y0)
        if band_h > 0:
            svg.rect(x0, band_y0, W_MARGIN, band_h, width=LIGHT, stroke="#bbb", fill="#fafafa")
    svg.text(W_MARGIN_X0 + W_MARGIN / 2, (NARTHEX_NORTH_Y + overflow_y) / 2,
             "SIDE CHAPELS / VESTIBULE  (#11–#14, #7)",
             size=0.75, anchor="middle", color="#888", angle=-90)
    svg.text(E_MARGIN_X0 + W_MARGIN / 2, (NARTHEX_NORTH_Y + overflow_y) / 2,
             "SIDE CHAPELS / VESTIBULE  (#17–#19, #8)",
             size=0.75, anchor="middle", color="#888", angle=-90)

    # ----------------------------------------------------------------------
    # North arrow (top-right of plan area)
    # ----------------------------------------------------------------------
    nax = EAST_WALL_X + 6.0
    nay = NORTH_WALL_Y - 6.0
    svg.line(nax, nay - 6, nax, nay + 4, width=MED)
    svg.polyline([(nax - 1.6, nay + 1.5), (nax, nay + 4), (nax + 1.6, nay + 1.5), (nax, nay + 4)],
                 width=MED, fill="#000")
    svg.text(nax, nay + 5.5, "N", size=2.0, anchor="middle", weight="bold")

    # ----------------------------------------------------------------------
    # Capacity summary table (right side of sheet)
    # ----------------------------------------------------------------------
    tx = EAST_WALL_X + 18.0     # left edge of table
    ty = NORTH_WALL_Y           # top of table (north)
    rows = [
        ("ZONE", "CONFIG", "CAP"),
        ("Inner pew banks (2)", "12 × 23 × 2", "552"),
        ("Outer pew banks (2)", "6 × 20 × 2", "240"),
        ("Pew seated subtotal", "", "792"),
        ("Overflow Zone A", "3 × 12 std", "36"),
        ("Overflow Zone B", "3 × 12 std", "36"),
        ("Standing subtotal", "", "72"),
        ("TOTAL OCCUPANCY", "", "864"),
        ("Stated goal", "", "860"),
        ("Margin", "", "+4"),
    ]
    col_w = [22.0, 17.0, 10.0]
    row_h = 2.5
    svg.text(tx, ty + 2.0, "CAPACITY SUMMARY", size=1.6, anchor="start", weight="bold")
    y = ty - 0.5
    for i, r in enumerate(rows):
        bold = (i == 0) or (r[0] in ("Pew seated subtotal", "Standing subtotal",
                                     "TOTAL OCCUPANCY"))
        fill = "#eee" if i == 0 else ("#f6f6f6" if bold else "none")
        svg.rect(tx, y - row_h, sum(col_w), row_h, width=LIGHT, fill=fill)
        x_cur = tx
        for j, val in enumerate(r):
            anchor = "end" if j == 2 else "start"
            xx = x_cur + (col_w[j] - 0.5 if anchor == "end" else 0.5)
            svg.text(xx, y - row_h + 0.8, val, size=0.95,
                     anchor=anchor, weight="bold" if bold else "normal")
            x_cur += col_w[j]
        y -= row_h

    # ----------------------------------------------------------------------
    # General notes (right side, below table)
    # ----------------------------------------------------------------------
    notes_x = tx
    notes_y = y - 4
    svg.text(notes_x, notes_y, "GENERAL NOTES", size=1.4, anchor="start", weight="bold")
    notes = [
        "1. PEW PRODUCT. Sauder Worship Seating Radiance Curved",
        f"   Pew, Model 4192 (All-Wood). Vendor: Sauder, Archbold",
        "   OH, 800.537.1530. Concentric radii about virtual apex",
        f"   on chapel axis {APEX_OFFSET_N:.0f}'-0\" N of north wall.",
        "   Final apex, per-arc seat counts, and custom radii to",
        "   be set by Sauder takeoff prior to fabrication.",
        "2. CONFIG SCOPE. Authorized for morning prayer only;",
        "   NOT authorized for Mass. For Mass revert to standard",
        "   layout (792 seated, no overflow).",
        "3. OVERFLOW. Zones A/B restricted to short-duration",
        "   supervised standing. Min adult ratio 1:30 per zone.",
        "   Standees remain outside sanctuary — no occupancy of",
        "   steps, predella, altar surround, or tabernacle.",
        "4. CENTER AISLE. Primary egress; remain clear at all times.",
        "5. ORGAN PLATFORM / CHOIR LOFT. Not used in this config.",
        "6. EGRESS. 864 occ × 0.2\"/occ = 172.8\" req'd = 14'-5\".",
        "   Verify narthex + side-chapel exit widths with AHJ.",
        "7. POSTED CAPACITY. Post in narthex per IBC §1004.3",
        "   after AHJ review.",
        "8. LITURGICAL REVIEW. Chaplain + Archdiocese of Detroit",
        "   Office of Christian Worship non-objection prior to use.",
        "",
        "CODE REFS:  Use Group A-3 (IBC 2021).",
        "Standing density §1004.5 — 5 sq ft/person nominal;",
        "provided 108 sq ft per zone (3 sq ft/standee).",
        "FLAG: AHJ acceptance required for reduced density;",
        "otherwise reduce per-zone capacity to 21 (108÷5).",
    ]
    ny = notes_y - 2.2
    for ln in notes:
        svg.text(notes_x, ny, ln, size=0.85, anchor="start")
        ny -= 1.4

    # ----------------------------------------------------------------------
    # Title block (bottom-right)
    # ----------------------------------------------------------------------
    tb_w = 70.0
    tb_h = 22.0
    tb_x = SHEET_W_FT - tb_w - 2.0
    tb_y = 2.0
    svg.rect(tb_x, tb_y, tb_w, tb_h, width=MED)
    # Subdivide
    svg.line(tb_x, tb_y + 16.0, tb_x + tb_w, tb_y + 16.0, width=LIGHT)
    svg.line(tb_x, tb_y + 10.0, tb_x + tb_w, tb_y + 10.0, width=LIGHT)
    svg.line(tb_x, tb_y + 5.0, tb_x + tb_w, tb_y + 5.0, width=LIGHT)
    svg.line(tb_x + tb_w * 0.55, tb_y, tb_x + tb_w * 0.55, tb_y + 10.0, width=LIGHT)

    svg.text(tb_x + 1.2, tb_y + tb_h - 2.0,
             "ORCHARD LAKE ST. MARY'S PREPARATORY",
             size=1.6, weight="bold")
    svg.text(tb_x + 1.2, tb_y + tb_h - 4.0,
             "Shrine Chapel of Our Lady of Orchard Lake",
             size=1.2)
    svg.text(tb_x + 1.2, tb_y + tb_h - 5.5,
             "3535 Indian Trail, Orchard Lake Village, MI 48324",
             size=0.9, color="#444")

    svg.text(tb_x + 1.2, tb_y + 14.0,
             "SHEET A-4.1  —  Maximum Assembly Layout, Option A",
             size=1.4, weight="bold")
    svg.text(tb_x + 1.2, tb_y + 12.0,
             "864 Total Occupancy (792 seated + 72 standing)", size=1.0)
    svg.text(tb_x + 1.2, tb_y + 10.8,
             f"Pews: Sauder {PEW_MODEL} — longitudinal-curved",
             size=0.85, color="#444")
    svg.text(tb_x + 1.2, tb_y + 9.7,
             "Ref: A-4 (W. J. Rozycki AIA, 8-21-1961, Job 58042)",
             size=0.85, color="#444")

    svg.text(tb_x + 1.2, tb_y + 8.5, "DRAWN:  __________", size=0.9)
    svg.text(tb_x + 1.2, tb_y + 7.0, "DATE:   __________", size=0.9)
    svg.text(tb_x + 1.2, tb_y + 5.5, "SCALE:  1/8\" = 1'-0\"  |  ARCH D", size=0.9)

    svg.text(tb_x + tb_w * 0.55 + 1.0, tb_y + 8.5,
             "OWNER:  Todd Covert, CFO / Interim Pres.", size=0.85)
    svg.text(tb_x + tb_w * 0.55 + 1.0, tb_y + 7.0,
             "LITURGICAL:  OLSM Chaplain", size=0.85)
    svg.text(tb_x + tb_w * 0.55 + 1.0, tb_y + 5.5,
             "AHJ:  West Bloomfield Twp. FM /", size=0.85)
    svg.text(tb_x + tb_w * 0.55 + 1.0, tb_y + 4.2,
             "      Oakland Co. Building Dept.", size=0.85)

    svg.text(tb_x + 1.2, tb_y + 3.5,
             "REV 1: Radiance Curved Pews (Sauder 4192) — OLSM 5/13/2026",
             size=0.85, color="#444")
    svg.text(tb_x + 1.2, tb_y + 1.5,
             "WORKING DRAFT — NOT FOR CONSTRUCTION — UNSEALED",
             size=1.0, weight="bold", color="#a00")

    # ----------------------------------------------------------------------
    # Sheet title bar (top)
    # ----------------------------------------------------------------------
    svg.text(SHEET_W_FT / 2, SHEET_H_FT - 4.0,
             "A-4.1 — MAXIMUM ASSEMBLY LAYOUT, OPTION A",
             size=2.6, anchor="middle", weight="bold")
    svg.text(SHEET_W_FT / 2, SHEET_H_FT - 7.0,
             "Shrine Chapel of Our Lady of Orchard Lake — Morning Prayer Configuration — 864 Occupancy",
             size=1.3, anchor="middle", color="#444")

    # Add corresponding DXF text for shell/zone labels
    dxf_text(OX + CHAPEL_W / 2 - 12, SOUTH_WALL_Y + 4.0, "NARTHEX #1", 1.2, "A-ANNO-TEXT")
    dxf_text(OX + CHAPEL_W / 2 - 14, SANCTUARY_SOUTH_Y + SANCTUARY_DEPTH - 2.0,
             "SANCTUARY #6", 1.2, "A-ANNO-TEXT")
    dxf_text(OX + 2.0, NARTHEX_NORTH_Y + 4.0, "NAVE #5", 1.2, "A-ANNO-TEXT")
    dxf_text(zoneA_x + 1.0, overflow_y + 4.0, "OVERFLOW ZONE A - 36 STANDING",
             0.8, "A-ANNO-TEXT")
    dxf_text(zoneB_x + 1.0, overflow_y + 4.0, "OVERFLOW ZONE B - 36 STANDING",
             0.8, "A-ANNO-TEXT")


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))

    # DXF setup
    dxf = ezdxf.new(dxfversion="R2010", setup=True)
    for layer, color in [
        ("A-WALL", 7),
        ("A-WALL-INT", 8),
        ("A-FURN-PEWS", 3),
        ("A-OCCP-OVERFLOW", 1),
        ("A-FLOR", 8),
        ("A-ANNO-TEXT", 7),
    ]:
        if layer not in dxf.layers:
            dxf.layers.new(name=layer, dxfattribs={"color": color})

    svg = Svg(SHEET_W_IN, SHEET_H_IN, SHEET_W_FT, SHEET_H_FT)
    draw_plan(svg, dxf)

    svg_path = os.path.join(out_dir, "A-4.1.svg")
    dxf_path = os.path.join(out_dir, "A-4.1.dxf")
    with open(svg_path, "w") as f:
        f.write(svg.render())
    dxf.saveas(dxf_path)

    print(f"Wrote {svg_path}")
    print(f"Wrote {dxf_path}")


if __name__ == "__main__":
    main()
