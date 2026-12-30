#!/usr/bin/env python3
"""A sample plan as a blockout: copy it, put your own plan's numbers in, add a line to VIEWS for each angle.

    python tools/art/blockout_sample.py OUT_DIR      writes guide-<view>.png (needs numpy, matplotlib and Pillow)
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blockout import Model  # noqa: E402

# eye, what it looks at (x, metres over the ground, z), field of view
VIEWS = {"above": ((-38, 26, -46), (0, 0, 4), 46), "street": ((0.5, 2, -26), (-4, 1.5, 10), 60)}
# name, middle x, z, width of its front, depth, which way the front looks (0 north, 90 east, 180 south, 270 west), walls, roof
PLAN = [("shop", -10, -6, 10, 9, 90, "#a9502f", "#6d4038"), ("house", -10, 8, 8, 9, 90, "#e4dcc4", "#4c5a63"), ("barn", 14, 4, 14, 10, 180, "#a13f33", "#8f9ba0")]


def height(x, z):
    """The ground: it falls to the north."""
    return np.interp(np.asarray(z, float), (-40, 40), (4, 0)) + 0 * np.asarray(x, float)


m = Model(height)
m.road([(0, -60), (0, -10), (2, 10), (2, 60)], 3, "#b7a383")
for name, x, z, w, d, yaw, walls, roof in PLAN:
    with m.at(x, z, yaw):
        m.gable(-w / 2, -d / 2, w / 2, d / 2, 3.2, 2.6, walls, roof)
        m.block(-0.6, d / 2, 0.6, d / 2 + 0.1, 2.2, "#3a2c22")  # its door
m.pen(8, 10, 20, 20)
m.tree(-3, 18)
for view, (eye, look, fov) in VIEWS.items():
    m.draw(os.path.join(sys.argv[1], f"guide-{view}.png"), eye, look, fov, (-40, -40, 40, 40))
    print("guide-" + view)
