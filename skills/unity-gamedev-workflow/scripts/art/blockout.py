#!/usr/bin/env python3
"""A floor plan as plain coloured blocks in 3D, drawn from any camera: the guide a picture model paints over, so concept art keeps the layout.

No Blender and no graphics card: a small z-buffer in numpy, a few seconds a picture. A plan's own script (blockout_sample.py) makes a Model,
puts blocks in it and calls draw(). x is east, z north, y up, in metres. Inside `with m.at(x, z, yaw):` the blocks are in the building's own
frame: x along its front, z out of its front door, y from the ground it stands on.
"""
import contextlib
import math

import numpy as np
from matplotlib.path import Path
from PIL import Image


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)


class Model:
    def __init__(self, height=lambda x, z: np.zeros(np.shape(x)), grass="#8fae58", sun=(-0.55, 0.75, -0.36)):
        self.height, self.grass = height, rgb(grass)
        self.sun = np.array(sun) / np.linalg.norm(sun)
        self.tris, self.paint, self.frame = [], [], (0.0, 0.0, 0.0, 0.0)

    # ---- where things stand
    def ground(self, x, z):
        return float(self.height(x, z))

    @contextlib.contextmanager
    def at(self, x, z, yaw=0.0, y=None):
        was, self.frame = self.frame, (x, self.ground(x, z) if y is None else y, z, math.radians(yaw))
        yield self
        self.frame = was

    def face(self, pts, colour):
        x, y, z, a = self.frame
        c, s = math.cos(a), math.sin(a)
        p = [np.array((x + u * c + v * s, y + h, z - u * s + v * c)) for u, h, v in pts]
        for i in range(1, len(p) - 1):
            self.tris.append((p[0], p[i], p[i + 1], rgb(colour)))

    def lay(self, poly, colour):
        """A patch painted on the ground (a road, a yard), over what was painted before: [(x, z)...] in the world."""
        self.paint.append((Path(poly), rgb(colour)))

    # ---- shapes
    def block(self, x0, z0, x1, z1, h, colour, y=0.0):
        c = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
        for (ax, az), (bx, bz) in zip(c, c[1:] + c[:1]):
            self.face([(ax, y, az), (bx, y, bz), (bx, y + h, bz), (ax, y + h, az)], colour)
        self.face([(x, y + h, z) for x, z in c], colour)

    def beam(self, a, b, t, h, colour):
        """A rail from a to b (x, y, z), t thick and h tall, on any slope."""
        n = math.hypot(b[0] - a[0], b[2] - a[2]) or 1
        ox, oz = (b[2] - a[2]) / n * t / 2, -(b[0] - a[0]) / n * t / 2
        for s in (1, -1):
            self.face([(a[0] + s * ox, a[1], a[2] + s * oz), (b[0] + s * ox, b[1], b[2] + s * oz),
                       (b[0] + s * ox, b[1] + h, b[2] + s * oz), (a[0] + s * ox, a[1] + h, a[2] + s * oz)], colour)
        self.face([(a[0] + ox, a[1] + h, a[2] + oz), (b[0] + ox, b[1] + h, b[2] + oz), (b[0] - ox, b[1] + h, b[2] - oz), (a[0] - ox, a[1] + h, a[2] - oz)], colour)

    def gable(self, x0, z0, x1, z1, wall, rise, walls, roof, along="x", eave=0.5, foot=1.6):
        """A house or barn: a stone foot down into the slope, walls, and a pitched roof with its ridge along x or z."""
        if foot:
            self.block(x0 - 0.05, z0 - 0.05, x1 + 0.05, z1 + 0.05, foot + 0.1, "#8d8880", -foot)
        self.block(x0, z0, x1, z1, wall, walls)
        flip = (lambda a, y, b: (a, y, b)) if along == "x" else (lambda a, y, b: (b, y, a))
        a0, a1, b0, b1 = (x0, x1, z0, z1) if along == "x" else (z0, z1, x0, x1)
        m, k = (b0 + b1) / 2, rise / ((b1 - b0) / 2)
        for a in (a0, a1):
            self.face([flip(a, wall, b0), flip(a, wall, b1), flip(a, wall + rise, m)], walls)
        for b in (b0 - eave, b1 + eave):
            self.face([flip(a0 - eave, wall - eave * k, b), flip(a1 + eave, wall - eave * k, b), flip(a1 + eave, wall + rise, m), flip(a0 - eave, wall + rise, m)], roof)

    def fence(self, line, colour="#5b4a30", rails=(0.45, 0.85, 1.25), post=1.4, step=2.4):
        """Posts and rails along a line of (x, z) in the world, down any slope."""
        for (x0, z0), (x1, z1) in zip(line, line[1:]):
            n = max(1, round(math.hypot(x1 - x0, z1 - z0) / step))
            p = [(x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n) for i in range(n + 1)]
            p = [(x, self.ground(x, z), z) for x, z in p]
            for x, y, z in p:
                self.block(x - 0.07, z - 0.07, x + 0.07, z + 0.07, post, colour, y)
            for a, b in zip(p, p[1:]):
                for r in rails:
                    self.beam((a[0], a[1] + r, a[2]), (b[0], b[1] + r, b[2]), 0.07, 0.1, colour)

    def pen(self, x0, z0, x1, z1, colour="#5b4a30", **k):
        self.fence([(x0, z0), (x1, z0), (x1, z1), (x0, z1), (x0, z0)], colour, **k)

    def tree(self, x, z, r=3.0, h=8.0, leaf="#5f8f3e"):
        with self.at(x, z):
            self.block(-0.25, -0.25, 0.25, 0.25, h * 0.5 + 0.5, "#6b4a30", -0.5)
            ring, mid = [(math.cos(i * math.pi / 4) * r, math.sin(i * math.pi / 4) * r) for i in range(8)], h * 0.62
            for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
                for top in (h, h * 0.3):
                    self.face([(a, mid, b), (c, mid, d), (0, top, 0)], leaf)

    def road(self, line, half, colour):
        left, right = [], []
        for i, (x, z) in enumerate(line):
            (a, b), (c, d) = line[max(i - 1, 0)], line[min(i + 1, len(line) - 1)]
            n = math.hypot(c - a, d - b) or 1
            left.append((x - (d - b) / n * half, z + (c - a) / n * half))
            right.append((x + (d - b) / n * half, z - (c - a) / n * half))
        self.lay(left + right[::-1], colour)

    # ---- the picture
    def draw(self, path, eye, look, fov, near, size=(2048, 1536)):
        """eye and look are (x, metres over the ground there, z); near is the plan's own box (x0, z0, x1, z1), where the ground is finely cut."""
        W, H = size
        eye, look = (np.array((p[0], self.ground(p[0], p[2]) + p[1], p[2]), float) for p in (eye, look))
        f = look - eye
        f /= np.linalg.norm(f)
        r = np.cross([0, 1, 0], f)
        r /= np.linalg.norm(r)
        u = np.cross(f, r)
        k = (H / 2) / math.tan(math.radians(fov) / 2)
        img = np.linspace(0, 1, H)[:, None, None] * (rgb("#e6eef2") - rgb("#9cc3e0")) + rgb("#9cc3e0") + np.zeros((H, W, 3))
        zb, land = np.zeros((H, W)), np.zeros((H, W), bool)

        def fill(pts, colour, is_land):
            poly = [np.array([np.dot(p - eye, r), np.dot(p - eye, u), np.dot(p - eye, f)]) for p in pts]
            kept = []
            for p, q in zip(poly, poly[1:] + poly[:1]):  # what's behind the eye is cut off
                if p[2] > 0.3:
                    kept.append(p)
                if (p[2] > 0.3) != (q[2] > 0.3):
                    kept.append(p + (q - p) * (0.3 - p[2]) / (q[2] - p[2]))
            s = [(W / 2 + p[0] * k / p[2], H / 2 - p[1] * k / p[2], 1 / p[2]) for p in kept]
            for i in range(1, len(s) - 1):
                (x0, y0, w0), (x1, y1, w1), (x2, y2, w2) = s[0], s[i], s[i + 1]
                area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
                lx, hx = max(0, int(min(x0, x1, x2))), min(W - 1, int(max(x0, x1, x2)) + 1)
                ly, hy = max(0, int(min(y0, y1, y2))), min(H - 1, int(max(y0, y1, y2)) + 1)
                if abs(area) < 1e-6 or lx > hx or ly > hy:
                    continue
                X, Y = np.arange(lx, hx + 1)[None, :] + 0.5, np.arange(ly, hy + 1)[:, None] + 0.5
                e1 = ((X - x0) * (y2 - y0) - (x2 - x0) * (Y - y0)) / area
                e2 = ((x1 - x0) * (Y - y0) - (X - x0) * (y1 - y0)) / area
                w = w0 + e1 * (w1 - w0) + e2 * (w2 - w0)
                box = np.s_[ly:hy + 1, lx:hx + 1]
                on = (e1 >= -1e-9) & (e2 >= -1e-9) & (e1 + e2 <= 1 + 1e-9) & (w > zb[box])
                zb[box][on], land[box][on], img[box][on] = w[on], is_land, colour

        def cuts(a, b):
            far = np.array([60, 160, 400, 900, 2500])
            return np.concatenate([a - far[::-1], np.arange(a, b, 2.5), [b], b + far])

        gx, gz = cuts(near[0], near[2]), cuts(near[1], near[3])
        gy = self.height(*np.meshgrid(gx, gz))
        P = lambda i, j: np.array((gx[i], gy[j, i], gz[j]))  # noqa: E731
        for j in range(len(gz) - 1):
            for i in range(len(gx) - 1):
                fill([P(i, j), P(i + 1, j), P(i + 1, j + 1)], self.grass, True)
                fill([P(i, j), P(i + 1, j + 1), P(i, j + 1)], self.grass, True)
        for a, b, c, colour in self.tris:
            n = np.cross(b - a, c - a)
            n = n / (np.linalg.norm(n) or 1)
            if np.dot(n, eye - a) < 0:
                n = -n
            fill([a, b, c], colour * (0.62 + 0.42 * max(0.0, float(np.dot(n, self.sun)))), False)
        # the ground's paint, pixel by pixel, from where each pixel of ground is; its slope shades it
        ys, xs = np.nonzero(land)
        d = 1 / zb[ys, xs]
        at = eye + f * d[:, None] + r * ((xs + 0.5 - W / 2) / k * d)[:, None] - u * ((ys + 0.5 - H / 2) / k * d)[:, None]
        colour = np.repeat(self.grass[None, :], len(d), 0)
        for shape, c in self.paint:
            colour[shape.contains_points(at[:, (0, 2)])] = c
        x, z = at[:, 0], at[:, 2]
        slope = np.stack([-(self.height(x + 1, z) - self.height(x - 1, z)) / 2, np.ones(len(d)), -(self.height(x, z + 1) - self.height(x, z - 1)) / 2], 1)
        light = (slope @ self.sun) / np.linalg.norm(slope, axis=1) / self.sun[1]
        img[ys, xs] = colour * np.clip(0.98 + 0.9 * (light - 1), 0.72, 1.12)[:, None]
        edge = np.zeros((H, W), bool)  # a thin line where the depth jumps, so the painter sees each part
        d = np.where(zb > 0, 1 / np.maximum(zb, 1e-6), 4000)
        edge[1:, :] |= np.abs(d[1:] - d[:-1]) > 0.035 * d[1:]
        edge[:, 1:] |= np.abs(d[:, 1:] - d[:, :-1]) > 0.035 * d[:, 1:]
        img[edge & (d < 300)] *= 0.45
        Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(path)
