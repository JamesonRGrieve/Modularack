# SPDX-License-Identifier: AGPL-3.0-or-later
"""A fully printed 10 in or 19 in rack frame, from the same plates and joints as the chassis.

Each side is a front post, an optional rear post and a side panel between them; a base
and a top tie the two sides together. Posts carry the EIA-310 hole pattern with captive
M6 nuts on their inner faces, so standard rack screws (or Modularack ears) fasten to them.

Posts are taller than a printer bed, so they are printed in segments of whole U. The
segments butt end to end and are carried by the side panel, whose own seams are kept
clear of the post seams: each part bridges the other's joints, like brickwork.

The base, top and side panels join their own segments with jigsaw knobs (`puzzle`), as a chassis does,
unless `puzzle_seams` is off (screwed splice strips).

With `dovetail_posts`, each post stands in the base (and the top on each post) on a sliding dovetail, the
tool-less box's wall-to-floor joint (`lid.CoverTab` in a `toolless.FloorSocket`), instead of screws into edge
inserts. A post prints front face down, so its tab sits flush with that face and widens toward it; the base
and top reach `POST_LIP` past the posts' faces to keep a lip over each groove. A post drops its tab through
the window beside its groove and slides `lid.SLIDE` along its own width to lock; the top goes on the same way
over all four. The side panels, still screwed to the posts and to the base and top, then hold every post
from sliding back.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from build123d import Part, Vector

from . import lid, toolless
from .component import Component
from .fasteners import M6_NUT_ACROSS_CORNERS, M6_NUT_HEIGHT, RACK_SCREW_CLEARANCE
from .joints import Hardware, edge_joint, edge_positions
from .layout import DEFAULT_BED, PUZZLE_SPLICE, SPLICE, Bed, Panel
from .plate import Edge, Frame, HexPocket, Plate, ThroughHole
from .standards import POST_INNER_EDGE_TO_HOLE, RACK_UNIT, RackStandard, rack_hole_heights

POST_WIDTH = 30.0
"""Post face width, from the opening edge outward."""
POST_THICKNESS = 9.0
SIDE_PANEL_THICKNESS = 9.0
BASE_THICKNESS = 7.0
NUT_POCKET_CLEARANCE = 0.3
POST_SEAM_CLEARANCE = 20.0
"""Side-panel seams stay at least this far from a post seam."""
MIN_POST_JOINTS = 2
POST_LIP = toolless.WALL_INSET
"""How far the base and top reach past the posts' faces, keeping a lip over each post's groove."""
POST_TAB_MARGIN = 2.0
"""From a post's low-u edge to its tab's window: the post covers its window once it has slid home."""
POST_JOINT_PITCH = 30.0
"""Closer than the default edge pitch, so even a short post segment gets two joints to its panel."""


@dataclass
class PrintedRack(Component):
    rack: RackStandard
    units: int
    depth: float
    four_post: bool = True
    bed: Bed = DEFAULT_BED
    puzzle_seams: bool = True
    """Join oversize panels' segments with jigsaw knobs instead of screwed splice strips."""
    dovetail_posts: bool = True
    """Posts stand in the base and carry the top on sliding dovetails instead of screws (module docstring)."""

    def __post_init__(self) -> None:
        if self.units < 1:
            raise ValueError("A rack is at least 1U tall")
        Component.__init__(self, f"rack_{self.rack.name}_{self.units}U")
        self.height = self.units * RACK_UNIT
        self.half_opening = self.rack.opening / 2
        self.outer_half_width = self.half_opening + POST_WIDTH
        max_units = int(max(self.bed.usable_x, self.bed.usable_y) // RACK_UNIT)
        count = math.ceil(self.units / max_units)
        self.segment_units = [self.units // count + (1 if k < self.units % count else 0) for k in range(count)]
        self.hardware = self._build().items

    def solids(self) -> dict[str, Part]:
        return {}

    def bill_of_materials(self) -> Counter[str]:
        return Counter(self.hardware)

    def _post_seams(self) -> list[float]:
        seams, z = [], 0.0
        for units in self.segment_units[:-1]:
            z += units * RACK_UNIT
            seams.append(z)
        return seams

    def _posts(self, side: int, rear: bool) -> list[Plate]:
        """Post segments for one corner. side: +1 left, -1 right."""
        b = BASE_THICKNESS
        posts: list[Plate] = []
        z = 0.0
        for index, units in enumerate(self.segment_units):
            height = units * RACK_UNIT
            if not rear:
                origin_y = self.half_opening if side > 0 else -self.outer_half_width
                frame = Frame(Vector(0, origin_y, b + z), Vector(0, 1, 0), Vector(1, 0, 0))
                hole_u = (
                    (self.rack.hole_spacing / 2 - self.half_opening)
                    if side > 0
                    else POST_WIDTH - POST_INNER_EDGE_TO_HOLE
                )
            else:
                origin_y = self.outer_half_width if side > 0 else -self.half_opening
                frame = Frame(Vector(self.depth, origin_y, b + z), Vector(0, -1, 0), Vector(-1, 0, 0))
                hole_u = POST_WIDTH - POST_INNER_EDGE_TO_HOLE if side > 0 else POST_INNER_EDGE_TO_HOLE
            name = f"{self.name}_{'left' if side > 0 else 'right'}_{'rear' if rear else 'front'}_post{index}"
            explode = Vector(1 if rear else -1, 0, 0)
            post = Plate(name, POST_WIDTH, height, POST_THICKNESS, frame, explode)
            for hole_z in rack_hole_heights(units):
                post.add(ThroughHole(hole_u, hole_z, RACK_SCREW_CLEARANCE))
                post.add(
                    HexPocket(
                        hole_u,
                        hole_z,
                        M6_NUT_ACROSS_CORNERS + NUT_POCKET_CLEARANCE,
                        M6_NUT_HEIGHT + NUT_POCKET_CLEARANCE,
                    )
                )
            self.add_child(post)
            posts.append(post)
            z += height
        return posts

    def _build(self) -> Hardware:
        b, d, w = BASE_THICKNESS, self.depth, self.outer_half_width
        splice = PUZZLE_SPLICE if self.puzzle_seams else SPLICE
        lip = POST_LIP if self.dovetail_posts else 0.0
        # Seams stay clear of the posts' sockets, which run across the base's and top's ends.
        posts_v = [(0.0, POST_WIDTH + 2.0), (2 * w - POST_WIDTH - 2.0, 2 * w)]
        hardware = Hardware([])
        self.base = Panel(
            f"{self.name}_base",
            d + 2 * lip,
            2 * w,
            b,
            Frame(Vector(-lip, -w, 0), Vector(1, 0, 0), Vector(0, 0, 1)),
            self.bed,
            keepouts_v=posts_v,
            explode_direction=Vector(0, 0, -1),
            splice=splice,
        )
        self.top = Panel(
            f"{self.name}_top",
            d + 2 * lip,
            2 * w,
            b,
            Frame(Vector(-lip, w, 2 * b + self.height), Vector(1, 0, 0), Vector(0, 0, -1)),
            self.bed,
            keepouts_v=posts_v,
            explode_direction=Vector(0, 0, 1),
            splice=splice,
        )
        self.add_child(self.base)
        self.add_child(self.top)
        keep = [(s - POST_SEAM_CLEARANCE, s + POST_SEAM_CLEARANCE) for s in self._post_seams()]
        front_end = POST_THICKNESS
        back_end = d - POST_THICKNESS if self.four_post else d
        for side in (1, -1):
            front = self._posts(side, rear=False)
            rear = self._posts(side, rear=True) if self.four_post else []
            if side > 0:
                frame = Frame(Vector(front_end, w, b), Vector(1, 0, 0), Vector(0, -1, 0))
                front_edge, rear_edge = Edge.U0, Edge.U1
            else:
                frame = Frame(Vector(back_end, -w, b), Vector(-1, 0, 0), Vector(0, 1, 0))
                front_edge, rear_edge = Edge.U1, Edge.U0
            panel = Panel(
                f"{self.name}_{'left' if side > 0 else 'right'}_side",
                back_end - front_end,
                self.height,
                SIDE_PANEL_THICKNESS,
                frame,
                self.bed,
                keepouts_v=keep,
                explode_direction=Vector(0, side, 0),
                splice=splice,
            )
            self.add_child(panel)
            stations = edge_positions(self.height, POST_JOINT_PITCH)
            hardware.items += edge_joint(list(front), panel, front_edge, stations).items
            if rear:
                hardware.items += edge_joint(list(rear), panel, rear_edge, stations).items
            for posts in (front, rear):
                if not posts:
                    continue
                if self.dovetail_posts:
                    self._dovetail(posts[0], self.base, top=False)
                    self._dovetail(posts[-1], self.top, top=True)
                else:
                    hardware.items += edge_joint(self.base, posts[0], Edge.V0).items
                    hardware.items += edge_joint(self.top, posts[-1], Edge.V1).items
                for post in posts:
                    joints = sum(
                        1 for f in post.features if isinstance(f, ThroughHole) and f.diameter < RACK_SCREW_CLEARANCE
                    )
                    if joints < MIN_POST_JOINTS:
                        raise ValueError(f"{post.name} has only {joints} joints to its side panel")
            hardware.items += edge_joint(self.base, panel, Edge.V0).items
            hardware.items += edge_joint(self.top, panel, Edge.V1).items
            hardware.items += panel.screws
        for panel in (self.base, self.top):
            hardware.items += panel.screws
        nuts = sum(
            1 for c in self.descendants() if isinstance(c, Plate) for f in c.features if isinstance(f, HexPocket)
        )
        hardware.items += ["M6 hex nut (ISO 4032)"] * nuts
        return hardware

    def _dovetail(self, post: Plate, panel: Panel, top: bool) -> None:
        """A dovetail tab on the post's end and its groove and window in the base (or top). Every window lies
        toward rack -y of its groove, so each post locks moving +y in the base, and the top, one piece over
        all four, locks moving -y over them."""
        c = lid.CLEARANCE
        f = post.frame
        edge = post.width if top else 0.0
        # The tab sits a slide and a margin in from the post's -y end, so its window stays under the post.
        if f.u.Y > 0:
            u0 = POST_TAB_MARGIN + lid.SLIDE + c
        else:
            u0 = post.length - POST_TAB_MARGIN - lid.SLIDE - c - lid.TAB_LENGTH
        u1 = u0 + lid.TAB_LENGTH
        if u0 < POST_TAB_MARGIN or u1 > post.length - POST_TAB_MARGIN:
            raise ValueError(f"{post.name} is too narrow for a dovetail and its slide")
        post.add(lid.CoverTab(u0, u1, edge, 1.0 if top else -1.0))

        def local(u: float, w: float = 0.0) -> Vector:
            return panel.frame.to_local(f.to_rack(Vector(u, edge, w)))

        a, z = local(u0).Y, local(u1).Y
        lock = (min(a, z) - c, max(a, z) + c)
        # Rack -y in the panel's v: the base's v runs +y, the top's -y.
        minus_y = panel.frame.direction_to_local(Vector(0, -1, 0)).Y
        window = (lock[0] - lid.SLIDE, lock[0]) if minus_y < 0 else (lock[1], lock[1] + lid.SLIDE)
        face = local(u0).X
        sign = -1.0 if face > local(u0, 1.0).X else 1.0
        probe_u = face + sign * lid.TAB_TOP / 2
        mid = (min(*lock, *window) + max(*lock, *window)) / 2
        located = panel.segment_at(probe_u, mid)
        if located is None:
            raise ValueError(f"{post.name}'s dovetail lands on a seam of {panel.name}")
        plate, lu, lv = located
        du, dv = lu - probe_u, lv - mid
        plate.add(
            toolless.FloorSocket(
                (lock[0] + dv, lock[1] + dv), (window[0] + dv, window[1] + dv), face + du, sign, along_v=True
            )
        )
