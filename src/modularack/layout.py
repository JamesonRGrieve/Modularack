# SPDX-License-Identifier: AGPL-3.0-or-later
"""Panels larger than the printer bed, split into plates joined by flush splices.

A panel is one logical flat surface (a floor, a wall). It is cut into segment
plates that each fit the bed. Neighbouring segments are joined by a splice strip
that sits in a rebate across the seam on the inner face, so both faces of the
panel stay flush. Countersunk screws pass down through the strip into heat-set
inserts in the segments, so seam loads travel along the layers of strip and
segment alike.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from enum import StrEnum

from build123d import Part, Vector

from . import puzzle
from .component import Component
from .fasteners import INSERT_M3_SHORT, M3_CLEARANCE, M3_COUNTERSINK_DIAMETER, screw_length
from .plate import Face, Frame, Plate, RectCut, ThroughHole, TopPocket

FIT_TOLERANCE = 0.05
"""How far a part's bounding box may pass the usable area and still fit: well inside the bed's margin."""


@dataclass(frozen=True)
class Bed:
    """The usable print area. Defaults are a Prusa MK3S/MK3S+ (250 x 210 x 210) less a margin."""

    x: float = 250.0
    y: float = 210.0
    z: float = 210.0
    margin: float = 5.0

    @property
    def usable_x(self) -> float:
        return self.x - 2 * self.margin

    @property
    def usable_y(self) -> float:
        return self.y - 2 * self.margin

    def fits(self, size: tuple[float, float, float]) -> bool:
        # Planned segments reach the usable area exactly, and OCCT's bounding boxes carry a little slack.
        a, b, h = (d - FIT_TOLERANCE for d in size)
        flat_fits = (a <= self.usable_x and b <= self.usable_y) or (a <= self.usable_y and b <= self.usable_x)
        return flat_fits and h <= self.z

    @classmethod
    def parse(cls, text: str) -> Bed:
        """A bed from "X x Y x Z" in mm, e.g. "350x350x350" (a margin of 5 mm is kept inside it)."""
        try:
            x, y, z = (float(part) for part in text.lower().replace(" ", "").split("x"))
        except ValueError:
            raise ValueError(f"A bed is XxYxZ in mm, e.g. 350x350x350; got {text!r}") from None
        if min(x, y, z) <= 0:
            raise ValueError(f"Bed sizes must be positive, got {text!r}")
        return cls(x, y, z)


MK3S_BED = Bed()
DEFAULT_BED = Bed.parse(os.environ["MODULARACK_BED"]) if os.environ.get("MODULARACK_BED") else MK3S_BED
"""The printer every design is sized for: `MODULARACK_BED` (XxYxZ mm, e.g. a large-format 350x350x350), or the
MK3S. Panels split into the fewest bed-sized segments, seams sit where the panel bends least, and the build
packs every part onto the fewest plates (`plates`)."""


class SeamStyle(StrEnum):
    STRIP = "strip"
    """A flush strip in rebates across the seam, screwed down into heat-set inserts."""
    PUZZLE = "puzzle"
    """Jigsaw knobs on the low segment's edge, dropped into ledged sockets in the high one (`puzzle`): no
    screws."""


@dataclass(frozen=True)
class SpliceSpec:
    style: SeamStyle = SeamStyle.STRIP
    width: float = 24.0
    thickness: float = 2.5
    clearance: float = 0.2
    screw_pitch: float = 35.0
    end_margin: float = 10.2
    """Strip ends stop this far from the panel or segment edge, clear of edge-insert reliefs (9.7 deep)."""
    min_run: float = 7.0
    """Shortest strip that still seats one countersunk screw."""

    @property
    def zone(self) -> float:
        """Half-width of the band around a seam that nothing else may use."""
        if self.style is SeamStyle.PUZZLE:
            return puzzle.REACH + puzzle.CLEARANCE + 2.0
        return self.width / 2 + self.clearance + 2.0

    @property
    def zone_before(self) -> float:
        """Depth of that band in front of a seam, in its low segment. A puzzle knob stands out past the low
        segment's edge into a socket in the high one, leaving only its root reliefs in front of the seam."""
        if self.style is SeamStyle.PUZZLE:
            return puzzle.ROOT_DEPTH + 2.0
        return self.zone

    @property
    def reach(self) -> float:
        """How far a segment's joint stands out past its edge, which the bed must leave room for."""
        return puzzle.REACH if self.style is SeamStyle.PUZZLE else 0.0


SPLICE = SpliceSpec()
PUZZLE_SPLICE = SpliceSpec(style=SeamStyle.PUZZLE)


EXTRA_SEGMENTS_TO_TRY = 3


def plan_seams(
    length: float,
    max_segment: float,
    keepouts: list[tuple[float, float]],
    zone: float,
    min_segment: float = 30.0,
    from_start: bool = False,
    last_extra: float = 0.0,
    zone_before: float | None = None,
) -> list[float]:
    """Seam positions that cut `length` into segments no longer than `max_segment`.

    A seam's band (position +/- zone) may not overlap any keepout interval. Seams start
    evenly spaced and slide to the nearest free position; if the keepouts leave no room,
    one more segment is tried, up to EXTRA_SEGMENTS_TO_TRY more.

    `from_start`: the panel bends most at its start (a side wall at its ear), so make each segment from there
    as long as the bed allows and push the seams as far back as they go, where the moment is least.

    `zone_before`: a seam's band reaches only this far in front of it (default `zone`).

    `last_extra`: the last segment may be this much longer. A puzzle seam's knobs stand out past the high edge
    of every segment but the last, so only the others give up their reach to the bed.
    """
    if length <= max_segment + last_extra:
        return []
    fewest = max(2, math.ceil((length - last_extra) / max_segment))
    for count in range(fewest, fewest + EXTRA_SEGMENTS_TO_TRY + 1):
        seams = _seams_for(length, max_segment, keepouts, zone, min_segment, count, from_start, last_extra, zone_before)
        if seams is not None:
            return seams
    raise ValueError(f"No seam layout clears the keepouts in a {length:.1f} mm panel")


SEAM_SEARCH_STEP = 0.5


def follow_seams(seams: list[float], length: float, zone: float) -> list[tuple[float, float]]:
    """Keepouts that leave a panel `length` long room for a seam only at each of `seams` (within a search step
    either way), so `plan_seams` lays its seams over another panel's."""
    window = zone + SEAM_SEARCH_STEP
    keepouts: list[tuple[float, float]] = []
    start = -1.0
    for seam in sorted(seams):
        keepouts.append((start, seam - window))
        start = seam + window
    keepouts.append((start, length + 1.0))
    return keepouts


def _seams_for(
    length: float,
    max_segment: float,
    keepouts: list[tuple[float, float]],
    zone: float,
    min_segment: float,
    count: int,
    from_start: bool = False,
    last_extra: float = 0.0,
    zone_before: float | None = None,
) -> list[float] | None:
    before = zone if zone_before is None else zone_before

    def free(position: float) -> bool:
        return all(position + zone <= a or position - before >= b for a, b in keepouts)

    seams: list[float] = []
    previous = 0.0
    for index in range(1, count):
        # As far back as the bed allows (leaving the rest a legal length), or evenly spaced.
        # From the start, leave each remaining segment at least half a bed: a stub at the far end has no room
        # for what the far end carries (a latch pocket, a brace's socket).
        floor = min(max_segment / 2, length / count)
        ideal = min(previous + max_segment, length - (count - index) * floor) if from_start else length * index / count
        candidates = sorted(
            (
                ideal + sign * offset * SEAM_SEARCH_STEP
                for offset in range(int(max_segment / SEAM_SEARCH_STEP))
                for sign in (1, -1)
            ),
            # From the start, a seam may only move forward of its ideal: back of it the segment is too long.
            key=lambda p: (from_start and p > ideal, abs(p - ideal)),
        )
        chosen = next(
            (
                p
                for p in candidates
                if free(p) and min_segment <= p - previous <= max_segment and p <= length - min_segment
            ),
            None,
        )
        if chosen is None:
            return None
        seams.append(chosen)
        previous = chosen
    return seams if length - previous <= max_segment + last_extra else None


@dataclass
class Panel(Component):
    """A logical flat surface, split into bed-sized segment plates joined by flush splices."""

    name: str
    length: float
    width: float
    thickness: float
    frame: Frame
    bed: Bed = DEFAULT_BED
    keepouts_u: list[tuple[float, float]] = field(default_factory=list)
    keepouts_v: list[tuple[float, float]] = field(default_factory=list)
    explode_direction: Vector = field(default_factory=lambda: Vector(0, 0, 0))
    splice: SpliceSpec = SPLICE
    reserve_start: float = 0.0
    """Bed length the first segment (at u = 0) must leave free: something printed with it (a one-piece ear)."""
    reserve_end: float = 0.0
    """The same for the last segment (at u = length)."""
    seams_from_start: bool = False
    """The panel bends most at u = 0 (a side wall at its ear): seams go as far back as the bed allows."""
    upright_start: int = 0
    """The first column of segments (at u = 0) prints standing up, +v (+1) or -v (-1) to the bed (a one-piece
    corner): its seam's knobs are teardrops (`puzzle`). 0: it prints flat."""
    upright_end: int = 0
    """The same for the last column (at u = length): that seam's teardrop knobs stand on the last segment."""

    def __post_init__(self) -> None:
        Component.__init__(self, self.name)
        portrait = (self.bed.usable_x, self.bed.usable_y)
        landscape = (self.bed.usable_y, self.bed.usable_x)

        def prints(m: tuple[float, float]) -> tuple[int, int]:
            count = math.ceil(self.length / m[0]) * math.ceil(self.width / m[1])
            # A side wall also wants the fewest seams along its length, which would cut across its bending.
            return count, math.ceil(self.width / m[1]) if self.seams_from_start else 0

        best = min((portrait, landscape), key=prints)
        # Plan along u as if the reserves were part of the panel, and keep seams out of them.
        start, end = self.reserve_start, self.reserve_end
        total = self.length + start + end
        keepouts_u = [(a + start, b + start) for a, b in self.keepouts_u]
        keepouts_u += [(-1.0, start)] if start else []
        keepouts_u += [(self.length + start, total + 1.0)] if end else []
        reach = self.splice.reach
        s = self.splice
        planned = plan_seams(
            total,
            best[0] - reach,
            keepouts_u,
            s.zone,
            from_start=self.seams_from_start,
            # A flipped seam's knobs stand on the last segment.
            last_extra=0.0 if self.upright_end else reach,
            zone_before=self.band_before,
        )
        self.seams_u = [seam - start for seam in planned]
        self.seams_v = plan_seams(
            self.width, best[1] - reach, self.keepouts_v, s.zone, last_extra=reach, zone_before=s.zone_before
        )
        if (self.upright_start or self.upright_end) and self.seams_v:
            raise ValueError(f"{self.name}: a segment split in height can't print upright")
        self.u_bounds = [0.0, *self.seams_u, self.length]
        self.v_bounds = [0.0, *self.seams_v, self.width]
        self.segments: dict[tuple[int, int], Plate] = {}
        for i in range(len(self.u_bounds) - 1):
            for j in range(len(self.v_bounds) - 1):
                u0, u1 = self.u_bounds[i], self.u_bounds[i + 1]
                v0, v1 = self.v_bounds[j], self.v_bounds[j + 1]
                frame = Frame(self.frame.to_rack(Vector(u0, v0, 0)), self.frame.u, self.frame.w)
                suffix = "" if len(self.u_bounds) == 2 and len(self.v_bounds) == 2 else f"_{i}{j}"
                plate = Plate(f"{self.name}{suffix}", u1 - u0, v1 - v0, self.thickness, frame, self.explode_direction)
                self.segments[(i, j)] = plate
                self.add_child(plate)
        self.splice_plates: list[Plate] = []
        self.screws: list[str] = []
        self._splice()

    def solids(self) -> dict[str, Part]:
        return {}

    def segment_at(self, u: float, v: float, margin: float = 0.0) -> tuple[Plate, float, float] | None:
        """The segment containing logical (u, v) at least `margin` from its edges, and the local point."""
        for (i, j), plate in self.segments.items():
            lu, lv = u - self.u_bounds[i], v - self.v_bounds[j]
            if plate.contains(lu, lv, margin):
                return plate, lu, lv
        return None

    @property
    def band_before(self) -> float:
        """How far a u seam's band reaches in front of it: `SpliceSpec.zone_before`, or the whole `zone` where
        a flipped seam (`upright_end`) cuts its sockets there."""
        return self.splice.zone if self.upright_end else self.splice.zone_before

    def in_splice_zone(self, u: float, v: float, clearance: float) -> bool:
        """Whether (u, v) comes within `clearance` of a seam's band: `zone` behind the seam, in its high
        segment, and `band_before` in front of it, in its low one, as `plan_seams` keeps it."""
        behind, before = self.splice.zone + clearance, self.band_before + clearance

        def near(x: float, seams: list[float]) -> bool:
            return any(seam - before < x < seam + behind for seam in seams)

        return near(u, self.seams_u) or near(v, self.seams_v)

    def _splice(self) -> None:
        for i in range(len(self.seams_u)):
            for j in range(len(self.v_bounds) - 1):
                self._join(self.segments[(i, j)], self.segments[(i + 1, j)], along_u=True, index=(i, j))
        for j in range(len(self.seams_v)):
            for i in range(len(self.u_bounds) - 1):
                self._join(self.segments[(i, j)], self.segments[(i, j + 1)], along_u=False, index=(i, j))

    def _join(self, low: Plate, high: Plate, along_u: bool, index: tuple[int, int]) -> None:
        """Splice `low` to `high` across their shared seam with a flush strip.

        along_u: the seam is a line of constant u and the strip runs along v. A strip end
        that meets a crossing seam stops clear of that seam's whole band.
        """
        s = self.splice
        i, j = index
        if s.style is SeamStyle.PUZZLE:
            self._join_puzzle(low, high, along_u, index)
            return
        half = s.width / 2 + s.clearance
        depth = s.thickness
        if self.thickness - depth < INSERT_M3_SHORT.length:
            raise ValueError(f"{self.name}: {self.thickness} mm is too thin for a flush splice")
        if along_u:
            span, crossing_before, crossing_after = low.width, j > 0, j + 1 < len(self.v_bounds) - 1
        else:
            span, crossing_before, crossing_after = low.length, i > 0, i + 1 < len(self.u_bounds) - 1
        start = s.zone if crossing_before else s.end_margin
        end = s.zone if crossing_after else s.end_margin
        run = span - start - end
        if run < s.min_run:
            raise ValueError(f"{self.name}: segment too narrow to splice")
        if run < s.screw_pitch:
            stations = [start + run / 2]
        else:
            count = math.floor(run / s.screw_pitch) + 1
            stations = [start + run * k / (count - 1) for k in range(count)]

        def place(along: float, across: float, plate: Plate) -> tuple[float, float]:
            """(along the seam, across it from the seam line) -> plate (u, v)."""
            if along_u:
                return (plate.length + across, along) if plate is low else (across, along)
            return (along, plate.width + across) if plate is low else (along, across)

        def rect(plate: Plate, sign: int) -> RectCut:
            (u0, v0), (u1, v1) = place(start - 1, 0.0, plate), place(span - end + 1, sign * half, plate)
            return RectCut(min(u0, u1), min(v0, v1), max(u0, u1), max(v0, v1), depth)

        low.add(rect(low, -1))
        high.add(rect(high, 1))
        corner_u, corner_v = place(start - 0.5, -s.width / 2, low)
        origin = low.frame.to_rack(Vector(corner_u, corner_v, self.thickness - depth))
        strip_size = (s.width, run + 1) if along_u else (run + 1, s.width)
        strip = Plate(
            f"{self.name}_splice_{'u' if along_u else 'v'}{i}{j}",
            *strip_size,
            depth - 0.1,
            Frame(origin, self.frame.u, self.frame.w),
            self.explode_direction,
        )
        for station in stations:
            for sign, plate in ((-1, low), (1, high)):
                pu, pv = place(station, sign * s.width / 4, plate)
                plate.add(TopPocket(pu, pv, INSERT_M3_SHORT.bore_diameter, 0, through=True))
                across = s.width / 2 + sign * s.width / 4
                along = station - start + 0.5
                su, sv = (across, along) if along_u else (along, across)
                strip.add(ThroughHole(su, sv, M3_CLEARANCE, Face.TOP, M3_COUNTERSINK_DIAMETER))
        self.splice_plates.append(strip)
        self.add_child(strip)
        length = screw_length(strip.thickness, INSERT_M3_SHORT.length, low.thickness - depth)
        self.screws += [f"M3x{length} countersunk (ISO 10642)", INSERT_M3_SHORT.name] * (2 * len(stations))

    def _join_puzzle(self, low: Plate, high: Plate, along_u: bool, index: tuple[int, int]) -> None:
        """Knobs on `low`'s edge into sockets in `high` (`puzzle`). Stations keep clear of the panel's edges
        and of a crossing seam's whole band, as a strip's ends do."""
        s = self.splice
        i, j = index
        if along_u:
            span, crossing_before, crossing_after = low.width, j > 0, j + 1 < len(self.v_bounds) - 1
            seam = low.length
        else:
            span, crossing_before, crossing_after = low.length, i > 0, i + 1 < len(self.u_bounds) - 1
            seam = low.width
        start = s.zone if crossing_before else puzzle.END_MARGIN
        end = s.zone if crossing_after else puzzle.END_MARGIN
        first = along_u and i == 0 and self.upright_start
        last = along_u and i == len(self.seams_u) - 1 and self.upright_end
        if first and last:
            raise ValueError(f"{self.name}: both segments of its only seam print upright")
        for station in puzzle.stations(span, start, end):
            if last:
                high.add(puzzle.PuzzleKnob(0.0, along_u, station, flip=True, down=self.upright_end))
                low.add(puzzle.PuzzleSocket(seam, along_u, station, flip=True, down=self.upright_end))
                continue
            low.add(puzzle.PuzzleKnob(seam, along_u, station, down=self.upright_start if first else 0))
            if not first:
                low.add(puzzle.PuzzleRootRelief(seam, along_u, station))
            high.add(puzzle.PuzzleSocket(0.0, along_u, station, down=self.upright_start if first else 0))
