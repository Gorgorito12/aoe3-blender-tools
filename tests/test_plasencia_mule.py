# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/plasencia_mule.py: the pieces that need no game files."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "aoe3_blender_tools"))
import plasencia_mule as pmu  # noqa: E402


def frame(rng, mirrored=False):
    q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    if (np.linalg.det(q) < 0) != mirrored:
        q[:, 0] = -q[:, 0]
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = q, rng.normal(size=3)
    return m


class Axes(unittest.TestCase):
    def test_the_nearest_turn_keeps_the_sign_it_is_told(self):
        rng = np.random.default_rng(3)
        for sign in (1.0, -1.0):
            q = pmu.orthogonal(rng.normal(size=(3, 3)), sign)
            np.testing.assert_allclose(q @ q.T, np.eye(3), atol=1e-12)
            self.assertAlmostEqual(np.linalg.det(q), sign)

    def test_a_scaled_mirrored_frame_loses_its_scale_and_stays_mirrored(self):
        m = frame(np.random.default_rng(5), mirrored=True)
        big = m.copy()
        big[:3, :3] *= 0.707
        unit, size = pmu.unscaled(big)
        np.testing.assert_allclose(unit, m, atol=1e-12)
        self.assertAlmostEqual(size, 0.707)

    def test_the_axes_are_found_from_the_same_mesh_on_two_rigs(self):
        rng = np.random.default_rng(11)
        base = np.array([[0.0, -1.0, 0.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]])
        rest, stock, true = {}, {}, {}
        for j, b in enumerate(pmu.NAMES):
            mirrored = j % 4 == 0
            stock[b], rest[b] = frame(rng, mirrored), frame(rng)
            tilt = frame(rng)[:3, :3]
            true[b] = pmu.orthogonal(base @ np.diag([1.0, -1.0 if mirrored else 1.0, 1.0]) + 0.15 * tilt,
                                     -1.0 if mirrored else 1.0)
        n = len(pmu.NAMES) * 12
        before, w = rng.normal(size=(n, 3)), np.zeros((n, len(pmu.NAMES)))
        w[np.arange(n), np.arange(n) % len(pmu.NAMES)] = 1.0
        after = np.zeros_like(before)
        for j, b in enumerate(pmu.NAMES):
            local = (np.linalg.inv(stock[b]) @ np.c_[before, np.ones(n)].T)[:3]
            after += w[:, j:j + 1] * ((rest[b][:3, :3] @ (0.89 * true[b] @ local)).T + rest[b][:3, 3])
        got, err = pmu.solve_axes(rest, stock, w, before, after, 0.89, rounds=50)
        self.assertLess(err, 1e-6)
        for b in pmu.NAMES:
            np.testing.assert_allclose(got[b], true[b], atol=1e-6)

    def test_the_two_sides_of_a_mirrored_texture_are_told_apart(self):
        uv = np.array([[0.1, 0.2], [0.1, 0.2]])
        w = np.ones((2, 1))
        pick = pmu.same_vertices(uv, uv, w, w, np.array([-0.3, 0.3]), np.array([0.34, -0.34]))
        self.assertEqual(pick.tolist(), [1, 0])
        with self.assertRaises(ValueError):
            pmu.same_vertices(uv, uv + 0.5, w, w, np.zeros(2), np.zeros(2))


class Stride(unittest.TestCase):
    def test_the_length_of_a_stride_is_found(self):
        class Track:
            length = 2.67

            def __call__(self, t):
                a = 2 * np.pi * t / 0.983
                return np.array([[np.sin(a), np.cos(2 * a), 0.0]])
        self.assertAlmostEqual(pmu.period(Track(), 0.8, 1.2), 0.983, delta=0.001)


if __name__ == "__main__":
    unittest.main()
