import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from strokes import _airborne, _bounce, _stroke, classify


def pose(x, y, left=False):
    rows = np.zeros((5, 56))
    rows[:, 3:5] = [100, .9]
    joints = rows[:, 5:].reshape(5, 17, 3)
    joints[:] = [200, 120, .95]
    joints[:, 9 if left else 10, 0] += x
    joints[:, 9 if left else 10, 1] += y
    return rows


class StrokeTests(unittest.TestCase):
    def test_ends_and_hands(self):
        for far in [False, True]:
            for left in [False, True]:
                for kind, direction in [('forehand', 1), ('backhand', -1)]:
                    flip = -1 if far != left else 1
                    rows = pose(np.array([25, 28, 20, -8, -15])*direction*flip,
                                [16, 20, 23, 4, -2], left)
                    shot = _stroke(rows, np.empty((0, 3)), 11, False, False, far, left)
                    self.assertEqual(shot, dict(kind=kind, overlay=True))

    def test_serve_needs_evidence(self):
        rows = pose([10, 8, 0, -10, -15], [12, -8, -22, 0, 20])
        self.assertEqual(_stroke(rows, np.empty((0, 3)), 11, True, False, False, False)['kind'], 'serve')
        self.assertNotEqual(_stroke(rows, np.empty((0, 3)), 11, False, False, False, False)['kind'], 'serve')
        self.assertEqual(_stroke(rows*0, np.empty((0, 3)), 11, True, False, False, False)['kind'], 'unknown')

    def test_slice_and_volley_keep_backhand(self):
        rows = pose([-29, -25, -5, 30, 35], [-4, 1, 19, 25, 18])
        for volley in (False, True):
            self.assertEqual(_stroke(rows, np.empty((0, 3)), 5, False, volley, False, False),
                             dict(kind='backhand', overlay=True, slice=True, **({'volley':True} if volley else {})))

    def test_airborne_requires_incoming_ball(self):
        arc = np.array([[i, 200, 210+(i-20)**2/10] for i in range(1, 46)])
        self.assertTrue(_airborne(arc, 0, 45, 5))
        self.assertFalse(_airborne(arc, 0, 45, 8))
        turn = np.vstack([arc, [46, 200, 260], [47, 200, 250]])
        self.assertTrue(_airborne(turn, 0, 45, 8))
        self.assertFalse(_airborne(arc[44:], 0, 45, 4))
        self.assertFalse(_airborne(arc[:34], 0, 45, 4))
        arc[38:, 2] -= np.arange(7)*10
        self.assertFalse(_airborne(arc, 0, 45, 4))

    def test_bounce_and_track_gaps(self):
        points = np.array([[i+4, 210, y] for i,y in enumerate([80,85,90,84,82])])
        self.assertTrue(_bounce(points, 0, 14))
        points[3:, 0] += 4
        self.assertFalse(_bounce(points, 0, 14))

    def test_bounds_and_preservation(self):
        hit = dict(frame=0, end='near', correction='serve')
        ball = dict(hits=[hit], paths=[], origin=0, speeds=[])
        classify(ball, np.zeros((1, 2, 56)))
        self.assertEqual(hit['stroke'], dict(kind='unknown'))
        self.assertEqual(hit['correction'], 'serve')
        self.assertEqual(hit['frame'], 0)
