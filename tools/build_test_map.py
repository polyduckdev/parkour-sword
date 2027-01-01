#!/usr/bin/env python3
"""Generates scenes/test_map.tscn (text scene, editable in the Godot editor afterwards) and docs/TEST_MAP.md.

    python3 tools/build_test_map.py            # writes <repo>/scenes/test_map.tscn + <repo>/docs/TEST_MAP.md
    python3 tools/build_test_map.py --check    # only run the layout checks, write nothing
    python3 tools/build_test_map.py --json F   # additionally dump every placed piece (world AABB) to F (used by tests)

Everything is placed from the readable tables below (ZONES).  Coordinates are Godot world metres:
+X = east (right of the spawn view), -Z = north (the direction the player faces at the spawn), Y = up.
Each zone has an origin; piece positions are relative to it, so a whole zone can be moved by changing one line.
`yaw` is degrees around Y (Godot convention: 90 turns a piece's local +X toward world -Z), only multiples of 90.

The layout is validated before anything is written:
  * no two solid pieces intersect (touching faces are fine) unless the pair is listed in ALLOWED_OVERLAPS
  * every piece rests on the ground, on top of another piece, or is a beam mounted between two side faces
  * everything is inside the floor, the spawn has a clear radius, dummies keep clearance from solids
"""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ----------------------------------------------------------------------------------------------------------------------
# Nominal model sizes (x, y, z) in metres, origin = centre of the footprint on the ground.
# These are the COLLISION sizes of assets/models/<name>.glb (the visible bevels/labels may stick out ~1 cm).
SIZE = {
    "floor_tile": (20.0, 0.5, 20.0),          # top at y = 0, slab goes down to -0.5
    "wall_050": (6.0, 0.5, 1.0), "wall_100": (6.0, 1.0, 1.0), "wall_150": (6.0, 1.5, 1.0), "wall_200": (6.0, 2.0, 1.0),
    "wall_250": (6.0, 2.5, 1.0), "wall_300": (6.0, 3.0, 1.0), "wall_400": (6.0, 4.0, 1.0), "wall_600": (6.0, 6.0, 1.0),
    "block_1": (4.0, 1.0, 4.0), "block_2": (4.0, 2.0, 4.0), "block_3": (4.0, 3.0, 4.0), "block_4": (4.0, 4.0, 4.0),
    "wallrun_wall": (14.0, 6.0, 1.0),
    "pillar": (1.5, 8.0, 1.5),
    "ramp": (4.0, 2.0, 8.0),                  # rises to 2 m toward local -Z
    "beam": (8.0, 0.4, 0.4),
    "crate": (1.0, 1.0, 1.0),
}
# (swing_bar: posts only, the bar between them is not solid)
# Models that are not one box: list of local boxes (x0, y0, z0, x1, y1, z1), taken from the collision meshes of the glb.
PARTS = {
    "swing_bar": [(-1.80, 0.0, -0.45, -1.20, 2.76, 0.45), (1.20, 0.0, -0.45, 1.80, 2.76, 0.45)],
    "house": [                                # door + porch on local +Z
        (-4.93, 0.0, -4.38, 4.93, 6.54, 3.92),    # walls 9 x 7 m, roof overhang, chimney; woodpile + chopping block at the back
        (-1.52, 0.0, 3.47, 1.52, 2.60, 5.02),     # porch: lean-to roof on two posts, 2.6 m at the wall, 2.1 m at the front
        (-4.33, 0.0, 3.61, -3.71, 0.90, 4.23),    # barrel beside the front wall
    ],
}
DUMMY_RADIUS = 0.42       # blocking capsule of scenes/dummy.tscn
FLOOR_TILES = 5           # 5 x 5 tiles of 20 m = 100 m x 100 m, centred on the origin
SPAWN_CLEAR_RADIUS = 8.0  # nothing solid closer than this to the spawn point
DUMMY_CLEARANCE = 1.0     # free space between a dummy capsule and the nearest solid piece

# ----------------------------------------------------------------------------------------------------------------------
# THE LAYOUT.  zone name -> origin (x, z), sign text, sign height, pieces.
# piece = (node name, model, x, z, yaw)  or  (node name, model, x, z, yaw, y)      (y = height of the piece's base)
# model "dummy" instances scenes/dummy.tscn.
P = lambda *a: a
ZONES = [
    # --- straight ahead of the spawn: every wall height side by side, 2 m gaps, 21 m of run-up -------------------------
    dict(name="HeightRow", origin=(0, -22), sign="HEIGHT ROW  0.5 - 6 m", sign_y=7.2, sign_at=(0, 0), pieces=[
        P("Wall_050", "wall_050", -28, 0, 0),
        P("Wall_100", "wall_100", -20, 0, 0),
        P("Wall_150", "wall_150", -12, 0, 0),
        P("Wall_200", "wall_200",  -4, 0, 0),
        P("Wall_250", "wall_250",   4, 0, 0),
        P("Wall_300", "wall_300",  12, 0, 0),
        P("Wall_400", "wall_400",  20, 0, 0),
        P("Wall_600", "wall_600",  28, 0, 0),
    ]),
    # --- right of the spawn: 5 dummies in a quincunx (3.5 m to the centre one), obstacles to attack out of a move --------
    dict(name="CombatYard", origin=(15, 0), sign="COMBAT YARD", sign_y=3.4, sign_at=(0, 0), pieces=[
        P("Dummy_1", "dummy", -2.5, -2.5, -90),     # behind the crate pair  -> vault kick
        P("Dummy_2", "dummy",  2.5, -2.5, -90),     # free standing
        P("Dummy_3", "dummy",  0.0,  0.0, -90),     # free standing, centre
        P("Dummy_4", "dummy", -2.5,  2.5, -90),     # 1.5 m behind the 1 m wall -> vault strike
        P("Dummy_5", "dummy",  2.5,  2.5, -90),     # 2 m in front of the 1 m block -> flip off the block
        P("VaultWall", "wall_100", -4.5, 2.5, 90),
        P("VaultCrate_A", "crate", -4.5, -2.0, 0),
        P("VaultCrate_B", "crate", -4.5, -3.0, 0),
        P("FlipBlock", "block_1", 6.5, 2.5, 0),
    ]),
    # --- left of the spawn, running south: vault chain with 5/4/3/2/5/2/4 m spacing, then the slide gate ---------------
    dict(name="VaultLane", origin=(-14, 0), sign="VAULT LANE", sign_y=3.0, sign_at=(0, 2), pieces=[
        P("Vault_1_Wall050", "wall_050", 0, 4, 0),
        P("Vault_2_Wall100", "wall_100", 0, 10, 0),
        P("Vault_3_Crate_A", "crate", -1, 15, 0),
        P("Vault_3_Crate_B", "crate",  0, 15, 0),
        P("Vault_3_Crate_C", "crate",  1, 15, 0),
        P("Vault_4_Wall100", "wall_100", 0, 19, 0),
        P("Vault_5_Wall050", "wall_050", 0, 22, 0),
        P("Vault_6_Crate_A", "crate", -1, 28, 0),
        P("Vault_6_Crate_B", "crate",  0, 28, 0),
        P("Vault_6_Crate_C", "crate",  1, 28, 0),
        P("Vault_7_Wall100", "wall_100", 0, 31, 0),
        P("Vault_8_Wall100", "wall_100", 0, 36, 0),
    ]),
    # --- end of the vault lane: beam with 1.05 m clearance between two crate stacks (slide under) ----------------------
    dict(name="SlideGate", origin=(-14, 42), sign="SLIDE GATE  1.05 m", sign_y=3.0, sign_at=(0, 0), pieces=[
        P("Post_L_Low",  "crate", -4.5, 0, 0, 0.0),
        P("Post_L_High", "crate", -4.5, 0, 0, 1.0),
        P("Post_R_Low",  "crate",  4.5, 0, 0, 0.0),
        P("Post_R_High", "crate",  4.5, 0, 0, 1.0),
        P("LowBeam", "beam", 0, 0, 0, 1.05),
    ]),
    # --- far left, running south: 1 m step, then 2 m blocks with 2 / 3 / 4 / 5 m gaps ---------------------------------
    dict(name="GapLine", origin=(-36, 0), sign="GAP LINE  2 / 3 / 4 / 5 m", sign_y=4.2, sign_at=(0, -6), pieces=[
        P("Step", "block_1", 0, -6, 0),
        P("Gap_0", "block_2", 0, -2, 0),
        P("Gap_1_2m", "block_2", 0, 4, 0),
        P("Gap_2_3m", "block_2", 0, 11, 0),
        P("Gap_3_4m", "block_2", 0, 19, 0),
        P("Gap_4_5m", "block_2", 0, 28, 0),
    ]),
    # --- south-west corner: stairs 1 -> 2 -> 3 -> 4 m (also drop / roll practice from 1..4 m) --------------------------
    dict(name="Stairs", origin=(-38, 42), sign="STAIRS  1 - 4 m", sign_y=6.0, sign_at=(2, 0), pieces=[
        P("Stair_1", "block_1", -6, 0, 0),
        P("Stair_2", "block_2", -2, 0, 0),
        P("Stair_3", "block_3",  2, 0, 0),
        P("Stair_4", "block_4",  6, 0, 0),
    ]),
    # --- behind the height row, running east (+X): lane A = left-right-left with a 4 m corridor,
    #     lane B = one wall on the right, then one wall on the left that leads onto a 3 m block ------------------------
    dict(name="WallRun", origin=(0, -37), sign="WALL RUN LANES", sign_y=7.2, sign_at=(-38, 0), pieces=[
        P("A_Left_1",  "wallrun_wall", -25,  2.5, 0),
        P("A_Right",   "wallrun_wall", -13,  7.5, 0),
        P("A_Left_2",  "wallrun_wall",  -1,  2.5, 0),
        P("B_Right",   "wallrun_wall", -25, -2.5, 0),
        P("B_Left_ToBlock", "wallrun_wall", 3, -7.5, 0),
        P("B_Block", "block_3", 14, -5, 0),
    ]),
    # --- east: two 4 m walls forming a corner, a 3 m platform closing the yard, two pillars as a 2 m chimney ------------
    dict(name="TicTacCorner", origin=(38, -6), sign="TIC-TAC / WALL STEP", sign_y=8.8, sign_at=(2, 2), pieces=[
        P("CornerWall_North", "wall_400", 0, 0, 0),
        P("CornerWall_West",  "wall_400", -3.5, 2.5, 90),
        P("Platform_3m", "block_3", 5, 1.5, 0),
        P("Pillar_L", "pillar", 3.25, 6.25, 0),
        P("Pillar_R", "pillar", 6.75, 6.25, 0),
    ]),
    # --- south-east, running north: ramp -> 2 m block -> 8 m balance beam (top flush at 2 m) -> 2 m block --------------
    dict(name="RampBeam", origin=(34, 30), sign="RAMP + BALANCE BEAM  2 m", sign_y=4.2, sign_at=(0, 0), pieces=[
        P("Ramp", "ramp", 0, 10, 0),
        P("Block_A", "block_2", 0, 4, 0),
        P("BalanceBeam", "beam", 0, -2, 90, 1.6),
        P("Block_B", "block_2", 0, -8, 0),
    ]),
    # --- south-east, running south: three swing bars, then a block to land on ------------------------------------------
    dict(name="SwingLine", origin=(20, 24), sign="SWING BARS  2.7 m", sign_y=4.4, sign_at=(0, 0), pieces=[
        P("Bar_1", "swing_bar", 0, 0, 0),
        P("Bar_2", "swing_bar", 0, 3.8, 0),
        P("Bar_3", "swing_bar", 0, 7.8, 0),
        P("Landing", "block_1", 0, 13, 0),
    ]),
    # --- north-east: stairs up to 3 m, then a row of dummies 3.2 m apart to drop onto ----------------------------------
    dict(name="DropYard", origin=(30, -30), sign="DROP ATTACKS", sign_y=5.0, sign_at=(0, 0), pieces=[
        P("Up_1", "block_1", -8, 0, 0),
        P("Up_2", "block_2", -4, 0, 0),
        P("Up_3", "block_3", 0, 0, 0),
        P("Dummy_1", "dummy", 4.6, 0, -90),
        P("Dummy_2", "dummy", 7.8, 0, -90),
        P("Dummy_3", "dummy", 11.0, 0, -90),
    ]),
    # --- south, behind the spawn: the house, door (and porch) turned toward the spawn, stepping stones to the roof -----
    dict(name="House", origin=(0, 30), sign="HOUSE", sign_y=6.5, sign_at=(0, 0), pieces=[
        P("House", "house", 0, 0, 180),
        # crate (1 m) -> block (2 m) -> porch roof (2.1-2.6 m, 1.5 m west of the block) -> main roof (eave at 2.8 m)
        P("RoofStep_Block", "block_2", 5, -6.5, 0),
        P("RoofStep_Crate_A", "crate", 4.5, -9, 0),
        P("RoofStep_Crate_B", "crate", 5.5, -9, 0),
    ]),
]

# Pairs of world piece names ("Zone/Node") that are ALLOWED to intersect.  Keep this empty unless it is on purpose.
ALLOWED_OVERLAPS = set()

ZONE_NOTES = {
    "DropYard": "Steps of 1, 2 and 3 m, then three dummies in a row 3.2 m apart: drop attacks (Blade = plunge, Kick = head "
                "stomp, Kick during a flip = heel drop) and stomp chains from head to head.",
    "SwingLine": "Three 2.7 m high bars with 3.8 and 4.0 m between them, then a 1 m block: grab with Hands, pump with forward / "
                 "back, let go with Jump or Flip on the way up and catch the next bar.",
    "HeightRow": "All eight walls (0.5 / 1.0 / 1.5 / 2.0 / 2.5 / 3.0 / 4.0 / 6.0 m) side by side, ascending west -> east, "
                 "2 m gaps between them, approached head-on from the spawn with 21 m of clear run-up.",
    "CombatYard": "Five training dummies in a quincunx (corner dummies 3.5 m from the centre one, 5 m from each other). "
                  "Dummy_1 stands 1.5 m behind a crate pair, Dummy_4 1.5 m behind a 1 m wall (vault strikes, approach from "
                  "the spawn side), Dummy_5 2 m in front of a 1 m block (flip / drop attacks). Dummy_2 and Dummy_3 are free.",
    "VaultLane": "6 m wide lane running south: 0.5 m wall, 1 m wall, crate row, 1 m wall, 0.5 m wall, crate row, 1 m wall, "
                 "1 m wall with 5 / 4 / 3 / 2 / 5 / 2 / 4 m of clear ground between them (chain vaults, both directions).",
    "SlideGate": "At the end of the vault lane: an 8 m beam with 1.05 m clearance mounted between two 2-crate stacks - slide "
                 "under it (standing height does not fit).",
    "GapLine": "1 m step, then five 2 m high blocks in a line with 2, 3, 4 and 5 m gaps: precision jumps, and ledge catches "
               "when a jump comes up short.",
    "Stairs": "Blocks of 1, 2, 3 and 4 m touching each other: 1 m steps up, and drops of 1-4 m for landing / roll practice.",
    "WallRun": "Two lanes running east behind the height row. Lane A: left wall, right wall, left wall with a 4 m corridor "
               "and 2 m of overlap for wall-to-wall transfers (14 m run-up). Lane B: a single right-hand wall, then a "
               "left-hand wall that ends 2 m before a 3 m block (run along the wall to reach the block).",
    "TicTacCorner": "Two 4 m walls forming an inside corner, closed on the east side by a 3 m platform (wall step from the "
                    "north wall onto the platform). South of the platform two pillars stand 2 m apart and 2 m in front of "
                    "it: tic-tac pillar -> pillar -> platform edge.",
    "RampBeam": "Ramp (8 m long, up to 2 m) onto a 2 m block, an 8 m balance beam flush with the block tops bridging to a "
                "second 2 m block. Running north.",
    "House": "The house (9 x 7 m walls, enterable, roof ridge at 5.8 m) with the door and porch turned toward the spawn and "
             "open ground around it (6 m to the vault lane). Stepping stones to the roof: two crates (1 m), a 2 m block, "
             "then a 1.5 m gap onto the porch roof (lean-to, 2.1 m at its front edge to 2.6 m at the wall) and from there onto the "
             "main roof (eave at 2.8 m). The block also gives a direct 1.1 m jump to the east edge of the main roof.",
}


# ----------------------------------------------------------------------------------------------------------------------
class Piece:
    def __init__(self, zone, name, model, x, z, yaw, y=0.0):
        self.zone, self.name, self.model = zone, name, model
        self.x, self.y, self.z, self.yaw = float(x), float(y), float(z), int(yaw) % 360
        if self.yaw % 90:
            raise SystemExit(f"{zone}/{name}: yaw must be a multiple of 90")
        self.dummy = model == "dummy"
        if self.dummy:
            r = DUMMY_RADIUS
            local = [(-r, 0.0, -r, r, 1.9, r)]
        elif model in PARTS:
            local = PARTS[model]
        else:
            sx, sy, sz = SIZE[model]
            local = [(-sx / 2, 0.0, -sz / 2, sx / 2, sy, sz / 2)]
        c = round(math.cos(math.radians(self.yaw)))
        s = round(math.sin(math.radians(self.yaw)))
        self.boxes = []                       # world boxes (lo, hi)
        for (x0, y0, z0, x1, y1, z1) in local:
            xs = [px * c + pz * s for px in (x0, x1) for pz in (z0, z1)]          # Godot yaw: x' = x cos + z sin
            zs = [-px * s + pz * c for px in (x0, x1) for pz in (z0, z1)]         #            z' = -x sin + z cos
            self.boxes.append(((self.x + min(xs), self.y + y0, self.z + min(zs)),
                               (self.x + max(xs), self.y + y1, self.z + max(zs))))
        self.lo = tuple(min(b[0][i] for b in self.boxes) for i in range(3))
        self.hi = tuple(max(b[1][i] for b in self.boxes) for i in range(3))

    @property
    def path(self):
        return f"{self.zone}/{self.name}"


def build_pieces():
    out, seen = [], set()
    for zn in ZONES:
        ox, oz = zn["origin"]
        for p in zn["pieces"]:
            name, model, x, z, yaw = p[:5]
            y = p[5] if len(p) > 5 else 0.0
            pc = Piece(zn["name"], name, model, ox + x, oz + z, yaw, y)
            if pc.path in seen:
                raise SystemExit(f"duplicate node name {pc.path}")
            seen.add(pc.path)
            out.append(pc)
    return out


EPS = 1e-4


def overlap_depth(a, b):
    """penetration depth per axis (<= 0 on an axis means separated or only touching); deepest pair of boxes"""
    best = None
    for alo, ahi in a.boxes:
        for blo, bhi in b.boxes:
            d = [min(ahi[i], bhi[i]) - max(alo[i], blo[i]) for i in range(3)]
            if best is None or min(d) > min(best):
                best = d
    return best


def check_layout(pieces, verbose=True):
    errors, notes = [], []
    half = FLOOR_TILES * SIZE["floor_tile"][0] / 2
    solids = [p for p in pieces if not p.dummy]
    dummies = [p for p in pieces if p.dummy]
    # 1. bounds + spawn
    for p in pieces:
        if p.lo[0] < -half + 1 or p.hi[0] > half - 1 or p.lo[2] < -half + 1 or p.hi[2] > half - 1:
            errors.append(f"{p.path} is outside the floor (or closer than 1 m to its edge)")
        dx = max(p.lo[0], min(0.0, p.hi[0])); dz = max(p.lo[2], min(0.0, p.hi[2]))
        if math.hypot(dx, dz) < SPAWN_CLEAR_RADIUS:     # (union box: conservative)
            errors.append(f"{p.path} is inside the {SPAWN_CLEAR_RADIUS} m spawn clear radius")
    # 2. intersections
    touching = []
    for i, a in enumerate(solids):
        for b in solids[i + 1:]:
            d = overlap_depth(a, b)
            if min(d) > EPS:
                if (a.path, b.path) in ALLOWED_OVERLAPS or (b.path, a.path) in ALLOWED_OVERLAPS:
                    notes.append(f"allowed overlap: {a.path} / {b.path}")
                else:
                    errors.append(f"OVERLAP {a.path} / {b.path}: depth x={d[0]:.3f} y={d[1]:.3f} z={d[2]:.3f}")
            elif min(d) > -EPS and sorted(d)[1] > EPS:
                touching.append((a, b, d))
    # 3. support: on the ground, on top of something, or mounted between two side faces
    for p in solids:
        if abs(p.lo[1]) < EPS:
            continue
        on_top = [q for q in solids if q is not p and abs(q.hi[1] - p.lo[1]) < EPS
                  and min(p.hi[0], q.hi[0]) - max(p.lo[0], q.lo[0]) > EPS
                  and min(p.hi[2], q.hi[2]) - max(p.lo[2], q.lo[2]) > EPS]
        if on_top:
            notes.append(f"{p.path} rests on {on_top[0].path}")
            continue
        side_faces = []
        for (a, b, d) in touching:
            if p in (a, b) and d[1] > EPS:       # vertical overlap -> they touch with side faces
                side_faces.append(b if a is p else a)
        if len(side_faces) >= 2:
            notes.append(f"{p.path} is mounted between {side_faces[0].path} and {side_faces[1].path}")
            continue
        errors.append(f"FLOATING {p.path}: base at y={p.lo[1]:.2f} with nothing under it and not mounted on two sides")
    # 4. dummies
    for d in dummies:
        for s in solids:
            for lo, hi in s.boxes:
                dx = max(lo[0] - d.x, 0.0, d.x - hi[0]); dz = max(lo[2] - d.z, 0.0, d.z - hi[2])
                gap = math.hypot(dx, dz) - DUMMY_RADIUS
                if gap < DUMMY_CLEARANCE - EPS:
                    errors.append(f"{d.path} is only {gap:.2f} m away from {s.path}")
        if abs(d.y) > EPS:
            errors.append(f"{d.path} does not stand on the ground")
    for i, a in enumerate(dummies):
        for b in dummies[i + 1:]:
            dist = math.hypot(a.x - b.x, a.z - b.z)
            if dist < 3.0 - EPS:
                errors.append(f"{a.path} and {b.path} are only {dist:.2f} m apart")
    for (a, b, d) in touching:
        notes.append(f"touching faces: {a.path} | {b.path}")
    if verbose:
        for n in notes:
            print("  note:", n)
        for e in errors:
            print("  ERROR:", e)
        print(f"layout check: {len(pieces)} pieces, {len(touching)} touching contacts, {len(errors)} errors")
    return errors, notes


# ----------------------------------------------------------------------------------------------------------------------
def fnum(v):
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def xform(x, y, z, yaw=0):
    """Godot text Transform3D (basis rows, then origin) for a rotation of `yaw` degrees around Y."""
    c = round(math.cos(math.radians(yaw)), 6)
    s = round(math.sin(math.radians(yaw)), 6)
    vals = (c, 0, s, 0, 1, 0, -s, 0, c, x, y, z)
    return "Transform3D(" + ", ".join(fnum(v) for v in vals) + ")"


def sun_transform():
    """Node whose -Z (light direction) points away from a sun standing in the west-south-west, ~49 deg above the horizon:
    the faces seen from the spawn are lit and every obstacle throws a visible shadow to its right (depth cue for jumps)."""
    to_sun = (-0.72, 0.95, 0.42)
    n = math.sqrt(sum(c * c for c in to_sun))
    zx, zy, zz = (c / n for c in to_sun)                 # node +Z = toward the sun
    xx, xy, xz = zz, 0.0, -zx                            # up x z
    n = math.hypot(xx, xz); xx, xz = xx / n, xz / n
    yx, yy, yz = (zy * xz - zz * xy, zz * xx - zx * xz, zx * xy - zy * xx)   # z x x
    rows = (xx, yx, zx, xy, yy, zy, xz, yz, zz, 0, 30, 0)
    return "Transform3D(" + ", ".join(fnum(v) for v in rows) + ")"


def build_tscn(pieces):
    models = ["floor_tile"] + sorted({p.model for p in pieces if not p.dummy and p.model != "swing_bar"})
    L = []
    A = L.append
    A("[gd_scene format=3]")
    A("")
    A('[ext_resource type="Shader" path="res://assets/sky.gdshader" id="sky_shader"]')
    A('[ext_resource type="Script" path="res://scripts/ui/combo.gd" id="combo"]')
    for m in models:
        A(f'[ext_resource type="PackedScene" path="res://assets/models/{m}.glb" id="m_{m}"]')
    A('[ext_resource type="PackedScene" path="res://scenes/dummy.tscn" id="s_dummy"]')
    A('[ext_resource type="PackedScene" path="res://scenes/swing_bar.tscn" id="s_swing_bar"]')
    A('[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="s_player"]')
    A('[ext_resource type="PackedScene" path="res://scenes/camera_rig.tscn" id="s_camera_rig"]')
    A('[ext_resource type="PackedScene" path="res://scenes/hud.tscn" id="s_hud"]')
    A('[ext_resource type="Script" path="res://scripts/world/kill_zone.gd" id="scr_kill_zone"]')
    A("")
    # ---- sky + environment: built-in resources only, valid for Forward+ / Mobile / Compatibility ----
    A('[sub_resource type="ShaderMaterial" id="sky_material"]')
    A('shader = ExtResource("sky_shader")')
    A("")
    A('[sub_resource type="Sky" id="sky"]')
    A('sky_material = SubResource("sky_material")')
    A("")
    A('[sub_resource type="Environment" id="environment"]')
    A("background_mode = 2")                      # sky
    A('sky = SubResource("sky")')
    A("ambient_light_source = 3")                 # sky
    A("ambient_light_sky_contribution = 0.35")
    A("ambient_light_color = Color(0.80, 0.79, 0.77, 1)")
    A("ambient_light_energy = 0.7")
    A("reflected_light_source = 2")               # sky
    A("tonemap_mode = 3")                         # ACES
    A("tonemap_white = 6.0")
    A("ssao_enabled = true")                      # Forward+ only, ignored elsewhere
    A("ssao_radius = 1.2")
    A("ssao_intensity = 1.2")
    A("ssao_power = 1.5")
    A("glow_enabled = true")                      # subtle: only very bright pixels (sun glints, hit flashes)
    A("glow_intensity = 0.35")
    A("glow_strength = 0.9")
    A("glow_bloom = 0.0")
    A("glow_hdr_threshold = 1.15")
    A("fog_enabled = true")                       # light distance haze that takes the sky colour
    A("fog_light_color = Color(0.74, 0.79, 0.84, 1)")
    A("fog_light_energy = 1.0")
    A("fog_sun_scatter = 0.15")
    A("fog_density = 0.0012")
    A("fog_aerial_perspective = 0.5")
    A("fog_sky_affect = 0.0")
    A("")
    A('[sub_resource type="StandardMaterial3D" id="outer_mat"]')
    A("albedo_color = Color(0.40, 0.41, 0.42, 1)")
    A("roughness = 0.95")
    A("")
    A('[sub_resource type="BoxMesh" id="outer_mesh"]')
    A('material = SubResource("outer_mat")')
    A("size = Vector3(600, 1, 600)")
    A("")
    A('[sub_resource type="BoxShape3D" id="outer_shape"]')
    A("size = Vector3(600, 1, 600)")
    A("")
    A('[sub_resource type="BoxShape3D" id="kill_zone_shape"]')
    A("size = Vector3(600, 10, 600)")
    A("")
    # ---- nodes ----
    A('[node name="TestMap" type="Node3D"]')
    A("")
    A('[node name="WorldEnvironment" type="WorldEnvironment" parent="."]')
    A('environment = SubResource("environment")')
    A("")
    A('[node name="Sun" type="DirectionalLight3D" parent="."]')
    A(f"transform = {sun_transform()}")
    A("light_color = Color(1, 0.94, 0.85, 1)")
    A("light_energy = 1.3")
    A("light_angular_distance = 0.5")
    A("shadow_enabled = true")
    A("shadow_blur = 1.5")
    A("directional_shadow_mode = 2")
    A("directional_shadow_blend_splits = true")
    A("directional_shadow_max_distance = 140.0")
    A("")
    A('[node name="SpawnPoint" type="Marker3D" parent="."]')
    A("gizmo_extents = 1.0")
    A("")
    A('[node name="Combo" type="CanvasLayer" parent="."]')
    A('script = ExtResource("combo")')
    A("")
    A('[node name="Surroundings" type="StaticBody3D" parent="."]')
    A(f"transform = {xform(0, -0.53, 0)}")
    A("")
    A('[node name="Mesh" type="MeshInstance3D" parent="Surroundings"]')
    A('mesh = SubResource("outer_mesh")')
    A("")
    A('[node name="Shape" type="CollisionShape3D" parent="Surroundings"]')
    A('shape = SubResource("outer_shape")')
    A("")
    A('[node name="HouseLight" type="OmniLight3D" parent="."]')
    A(f"transform = {xform(0, 2.35, 30)}")
    A("light_color = Color(1, 0.72, 0.42, 1)")
    A("light_energy = 1.6")
    A("omni_range = 7.5")
    A("light_specular = 0.3")
    A("")
    A('[node name="Floor" type="Node3D" parent="."]')
    A("")
    t = SIZE["floor_tile"][0]
    for r in range(FLOOR_TILES):
        for c in range(FLOOR_TILES):
            x = (c - (FLOOR_TILES - 1) / 2) * t
            z = (r - (FLOOR_TILES - 1) / 2) * t
            A(f'[node name="Floor_{r}_{c}" parent="Floor" instance=ExtResource("m_floor_tile")]')
            A(f"transform = {xform(x, 0, z)}")
            A("")
    for zn in ZONES:
        ox, oz = zn["origin"]
        A(f'[node name="{zn["name"]}" type="Node3D" parent="."]')
        A(f"transform = {xform(ox, 0, oz)}")
        A("")
        for p in zn["pieces"]:
            name, model, x, z, yaw = p[:5]
            y = p[5] if len(p) > 5 else 0.0
            res = "s_dummy" if model == "dummy" else ("s_swing_bar" if model == "swing_bar" else f"m_{model}")
            A(f'[node name="{name}" parent="{zn["name"]}" instance=ExtResource("{res}")]')
            A(f"transform = {xform(x, y, z, yaw)}")
            A("")
        sx, sz = zn["sign_at"]
        A(f'[node name="Sign" type="Label3D" parent="{zn["name"]}"]')
        A(f"transform = {xform(sx, zn['sign_y'], sz)}")
        A("pixel_size = 0.007")
        A("billboard = 1")
        A("visibility_range_end = 45.0")
        A("visibility_range_end_margin = 8.0")
        A("visibility_range_fade_mode = 1")
        A("modulate = Color(1, 1, 1, 0.85)")
        A("outline_modulate = Color(0.05, 0.08, 0.12, 0.8)")
        A(f'text = "{zn["sign"]}"')
        A("font_size = 64")
        A("outline_size = 14")
        A("")
    A('[node name="KillZone" type="Area3D" parent="."]')
    A(f"transform = {xform(0, -15, 0)}")
    A("collision_layer = 0")
    A("collision_mask = 2")
    A("monitorable = false")
    A('script = ExtResource("scr_kill_zone")')
    A("")
    A('[node name="CollisionShape3D" type="CollisionShape3D" parent="KillZone"]')
    A('shape = SubResource("kill_zone_shape")')
    A("")
    A('[node name="Player" parent="." instance=ExtResource("s_player")]')
    A("")
    A('[node name="CameraRig" parent="." instance=ExtResource("s_camera_rig")]')
    A("")
    A('[node name="HUD" parent="." instance=ExtResource("s_hud")]')
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------------------------------------------------
SYMBOL = {"swing_bar": "-", "wallrun_wall": "W", "pillar": "P", "ramp": "/", "beam": "~", "crate": "c", "house": "H", "dummy": "d",
          "block_1": "1", "block_2": "2", "block_3": "3", "block_4": "4"}


def ascii_map(pieces):
    """top-down sketch, north (-Z) at the top: 1 column = 1 m, 1 row = 2 m."""
    half = int(FLOOR_TILES * SIZE["floor_tile"][0] / 2)
    cols, rows = 2 * half, half
    g = [["." for _ in range(cols)] for _ in range(rows)]
    order = sorted(pieces, key=lambda p: (p.dummy, p.hi[1]))

    def cells(lo, hi, cell, n):
        """indices of the cells a span covers: thin things only mark the cell that holds their centre"""
        if hi - lo <= cell + 1e-6:
            return [min(n - 1, max(0, int(math.floor(((lo + hi) / 2 + half) / cell))))]
        return [i for i in range(n) if min(hi, -half + (i + 1) * cell) - max(lo, -half + i * cell) >= cell / 2 - 1e-6]

    for p in order:
        sym = SYMBOL.get(p.model, "#" if p.model.startswith("wall_") else "?")
        for lo, hi in p.boxes:
            if hi[1] - lo[1] < 1.0 and len(p.boxes) > 1:
                continue                      # small props of a compound model
            for r in cells(lo[2], hi[2], 2.0, rows):
                for c in cells(lo[0], hi[0], 1.0, cols):
                    g[r][c] = sym
    g[(0 + half) // 2][half] = "S"
    out = ["      " + "".join(("%-10s" % (f"{x:+d}" if x else "0")) for x in range(-half, half, 10)) + " x",
           "      " + ("|" + " " * 9) * (cols // 10)]
    for r in range(rows):
        z = -half + 2 * r
        out.append(("%+4d  " % z if r % 5 == 0 else "      ") + "".join(g[r]))
    out.append("   z")
    return "\n".join(out)


def build_map_md(pieces, notes):
    by_zone = {}
    for p in pieces:
        by_zone.setdefault(p.zone, []).append(p)
    L = []
    A = L.append
    A("# Test map (`res://scenes/test_map.tscn`)")
    A("")
    A("Generated by `tools/build_test_map.py` - **edit the table in that script and run it again** "
      "(`python3 tools/build_test_map.py`), or edit the scene in the Godot editor (then do not regenerate, the generator "
      "overwrites the scene).")
    A("")
    A("100 m x 100 m flat floor (5 x 5 `floor_tile`), spawn at the origin, the player faces **-Z = north = up** in the "
      "sketch. +X is east (right). One character = 1 m wide, one row = 2 m deep.")
    A("")
    A("```")
    A(ascii_map(pieces))
    A("```")
    A("")
    A("Legend: `S` spawn, `#` wall (0.5-6 m), `W` wall-run wall (14 x 6 m), `1`-`4` block of that height in metres, "
      "`P` pillar (8 m), `/` ramp, `~` beam, `c` crate (1 m), `H` house, `d` training dummy.")
    A("")
    A("## Zones")
    A("")
    for zn in ZONES:
        ps = by_zone[zn["name"]]
        lo = [min(p.lo[i] for p in ps) for i in (0, 2)]
        hi = [max(p.hi[i] for p in ps) for i in (0, 2)]
        A(f"### {zn['name']}  (origin x={zn['origin'][0]}, z={zn['origin'][1]}; covers x {lo[0]:g}..{hi[0]:g}, "
          f"z {lo[1]:g}..{hi[1]:g})")
        A(ZONE_NOTES.get(zn["name"], ""))
        A("")
        A("| node | model | world x | world z | base y | yaw |")
        A("|---|---|---|---|---|---|")
        for p in ps:
            A(f"| {p.name} | {p.model} | {p.x:g} | {p.z:g} | {p.y:g} | {p.yaw} |")
        A("")
    A("## Other nodes")
    A("")
    A("- `WorldEnvironment` (procedural clear-day sky, sky ambient, filmic tonemap, light haze, subtle SSAO/glow) and `Sun` "
      "(DirectionalLight3D with soft shadows, standing in the west-south-west: faces seen from the spawn are lit, shadows fall to the right).")
    A("- `SpawnPoint` (Marker3D at the origin, -Z forward), `Player`, `CameraRig`, `HUD` (instances of the shared scenes).")
    A("- `KillZone`: Area3D 15 m below the floor (mask = layer 2). A body with a `respawn()` method that falls off the "
      "map is respawned (`scripts/world/kill_zone.gd`).")
    A("- every zone has a `Sign` (billboard Label3D) with its name; hide or delete them freely.")
    A("")
    A("## Intended contacts (checked by the generator)")
    A("")
    A("No two solid pieces intersect. These pieces touch on purpose:")
    A("")
    for n in notes:
        if not n.startswith("allowed"):
            A(f"- {n}")
    for n in notes:
        if n.startswith("allowed"):
            A(f"- {n}")
    A("")
    A("Distances that matter: sprint 9 m/s, running jump 4-6 m, hands reach ledges up to ~2.8 m from a jump and ~3.3 m "
      "with a wall step, vaults work on obstacles 0.55-1.35 m high.")
    return "\n".join(L) + "\n"


def main():
    pieces = build_pieces()
    errors, notes = check_layout(pieces)
    if errors:
        raise SystemExit("layout check FAILED - nothing written")
    if "--json" in sys.argv:
        path = sys.argv[sys.argv.index("--json") + 1]
        with open(path, "w") as f:
            json.dump([dict(path=p.path, model=p.model, lo=p.lo, hi=p.hi, yaw=p.yaw, dummy=p.dummy,
                            compound=p.model in PARTS) for p in pieces], f, indent=1)
        print("wrote", path)
    if "--check" in sys.argv:
        return
    os.makedirs(os.path.join(ROOT, "scenes"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "scenes", "test_map.tscn"), "w") as f:
        f.write(build_tscn(pieces))
    with open(os.path.join(ROOT, "docs", "TEST_MAP.md"), "w") as f:
        f.write(build_map_md(pieces, notes))
    print("wrote scenes/test_map.tscn and docs/TEST_MAP.md")


if __name__ == "__main__":
    main()
