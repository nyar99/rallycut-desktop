"""Check recovery on simulated shots independently integrated at 3 kHz."""
import unittest

from test_shot_speed import recording
from launch_fit import supplement, timed_exchange


class ReconstructionTests(unittest.TestCase):
    def test_missing_bounce(self):
        for side in (0, 1):
            paths, layout, tracks, origin, _ = recording(side, .5)
            hit = dict(frame=30, end=('near', 'far')[side])
            ball = dict(paths=[paths[0][:26]], court=layout, origin=origin,
                        hits=[hit], speeds=[])
            supplement(ball, tracks)
            shot, = ball['speeds']
            self.assertEqual(shot['method'], 'partial')
            self.assertAlmostEqual(shot['launchMps'], 25, delta=2)
            self.assertNotIn('bounce', shot)
            self.assertNotIn('mps', shot)
            supplement(ball, tracks)
            self.assertEqual(ball['speeds'], [shot])

    def test_reject_static_and_cross_contact_bounce(self):
        _, layout, tracks, origin, _ = recording(0)
        ball = dict(paths=[[[i, 340, 215] for i in range(30, 61)]],
                    court=layout, origin=origin,
                    hits=[dict(frame=30, end='near'), dict(frame=55, end='far')],
                    speeds=[dict(hit=30, bounce=60, launchMps=30)])
        supplement(ball, tracks)
        self.assertFalse(ball['speeds'])

    def test_timing_needs_audio_and_recent_poses(self):
        paths, layout, tracks, origin, _ = recording(0)
        tracks[:, 1] = recording(1)[2][:, 1]
        hits = [dict(frame=30, end='near', audio=True),
                dict(frame=72, end='far', audio=False)]
        ball = dict(paths=[paths[0][:2]], court=layout, origin=origin,
                    hits=hits, speeds=[])
        supplement(ball, tracks)
        self.assertFalse(ball['speeds'])
        hits[1]['audio'] = True
        supplement(ball, tracks)
        shot, = ball['speeds']
        self.assertEqual(shot['method'], 'timing')
        self.assertGreater(shot['launchMps'], 24/1.4)
        self.assertIsNone(timed_exchange((0, 12, 1), (0, -12, 6), 42))
