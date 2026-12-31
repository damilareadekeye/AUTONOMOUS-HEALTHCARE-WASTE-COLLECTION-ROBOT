"""Is the storage drop point free? Geometry only: laser beams against the footprint of a container.

Used by the task manager before it releases a container (docs/07_Task_Manager_Design.md). A beam that crosses
the footprint must travel all the way through it. If it stops earlier, something stands on the drop point or
between the robot and the drop point. The laser sees one horizontal plane, so an object that is entirely lower
or higher than that plane is not noticed.
"""
import math

import numpy as np

FREE, BLOCKED, UNKNOWN = 'free', 'blocked', 'unknown'
CONTAINER_SIZE = 0.40      # m, side of the square container (hcw_world/models/hcw_container_*/model.sdf)
# The checked area, in the frame of the drop point (x along the wall, y towards it), measured from its centre.
# Along the wall it is wider than the container: the robot can be 0.2 m off there (measured 0.21 m on 2026-12-31),
# because a plain corridor wall gives the laser nothing to line up with. Towards the wall it is a little smaller,
# so that the wall itself, 0.12 m behind the container, never counts as an obstacle.
HALF_ALONG = CONTAINER_SIZE / 2 + 0.15
HALF_DEPTH = CONTAINER_SIZE / 2 - 0.05
MIN_HITS = 3               # beams that must stop early before the drop point counts as blocked
MIN_BEAMS = 40             # beams that must cross the area (about 80 do from the storage stop, few from further away)
MIN_SEEN = 0.5             # share of the crossing beams that must give a usable range, otherwise the answer is UNKNOWN


def drop_point_state(ranges, angle_min, angle_increment, range_min, laser, drop):
    """FREE, BLOCKED or UNKNOWN for one scan. laser and drop are (x, y, yaw) in the map frame."""
    r = np.asarray(ranges, dtype=float)
    angles = laser[2] + angle_min + angle_increment * np.arange(r.size)
    # beam origin and directions in the frame of the drop point
    c, s = math.cos(drop[2]), math.sin(drop[2])
    dx, dy = laser[0] - drop[0], laser[1] - drop[1]
    ox, oy = c * dx + s * dy, -s * dx + c * dy
    ux, uy = np.cos(angles - drop[2]), np.sin(angles - drop[2])
    # distance along each beam where it enters and leaves the area
    enter, leave = np.full(r.size, -np.inf), np.full(r.size, np.inf)
    for o, u, half in ((ox, ux, HALF_ALONG), (oy, uy, HALF_DEPTH)):
        u = np.where(np.abs(u) < 1e-9, 1e-9, u)
        a, b = (-half - o) / u, (half - o) / u
        enter, leave = np.maximum(enter, np.minimum(a, b)), np.minimum(leave, np.maximum(a, b))
    crosses = (leave > enter) & (leave > 0)
    n = int(crosses.sum())
    if n < MIN_BEAMS:
        return UNKNOWN
    r, leave = r[crosses], leave[crosses]
    seen = ~np.isnan(r) & (r >= range_min)          # +inf is usable: the beam met nothing
    if int((seen & (r < leave)).sum()) >= MIN_HITS:
        return BLOCKED
    return FREE if seen.sum() >= MIN_SEEN * n else UNKNOWN
