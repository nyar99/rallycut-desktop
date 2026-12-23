"""Synthetic fixed-camera flights with known contact and bounce times."""
import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from shot_speed import estimate, uninterrupted


def recording(side,slowdown=0.):
    sign = 1 if side==0 else -1
    layout = dict(matrix=[[700,-480,480*19.5],[0,-270,270*19.5+700*1.7],[0,-1,19.5]])
    def project(x,y,h):
        return [480+700*x/(19.5-y),270+700*(1.7-h)/(19.5-y)]
    tracks = np.zeros((30,2,56))
    u,v = project(-1,sign*12.55,0)
    tracks[:,side,:5] = [u/1.5,v/1.5-25,20,50,.95]
    # Travel 20 m in depth and 2 m across the court in exactly one second.
    # Independently integrate horizontal and vertical velocities at 3 kHz.
    times = np.arange(3000)/3000
    damping = 1+slowdown*times
    weights = np.r_[0,np.cumsum(1/damping)/3000]
    gravity = np.r_[0,np.cumsum(9.8*(times+slowdown*times**2/2)/damping)/3000]
    vz = (gravity[-1]-1.2)/weights[-1]
    path = []
    for j in range(36):
        t = j/30
        h = 1.2+vz*weights[j*100]-gravity[j*100] if j<=30 else 4*(t-1)
        q = weights[j*100]/weights[-1] if j<=30 else t
        path.append([30+j,*project(-1+2*q,sign*(12-20*q),h)])
    delay = np.hypot(1,19.5-sign*12.55)/343
    audio = (np.array([1+delay+.5/30]),np.array([24.]))
    return [path],layout,tracks,0,audio


class SpeedTests(unittest.TestCase):
    def test_known_average_both_directions(self):
        for side in (0,1):
            shots = estimate(*recording(side))
            self.assertEqual(len(shots),1)
            self.assertEqual(shots[0]['end'],('near','far')[side])
            self.assertEqual((shots[0]['hit'],shots[0]['bounce']),(30,60))
            self.assertAlmostEqual(shots[0]['mps'],np.hypot(20,2),places=2)

    def test_contact_includes_vertical_velocity_and_slowdown(self):
        for side in (0,1):
            for drag in (0.,.25,.50):
                shot, = estimate(*recording(side,drag))
                t = np.arange(3000)/3000
                elapsed = np.mean(1/(1+drag*t))
                vertical = (9.8*np.mean((t+drag*t*t/2)/(1+drag*t))-1.2)/elapsed
                launch = np.hypot(np.hypot(20,2)/elapsed,vertical)
                self.assertAlmostEqual(shot['launchMps'],launch,delta=.02)
                self.assertGreater(shot['launchMps'],shot['mps'])

    def test_no_guess_when_evidence_missing(self):
        paths,layout,tracks,origin,audio = recording(0)
        self.assertFalse(estimate(paths,None,tracks,origin,audio))
        self.assertFalse(estimate(paths,layout,None,origin,audio))
        self.assertFalse(estimate(paths,layout,tracks,origin,None))
        self.assertFalse(estimate([paths[0][:31]],layout,tracks,origin,audio))
        self.assertFalse(estimate([paths[0][10:]],layout,tracks,origin,audio))

    def test_apex_is_not_contact(self):
        points = np.array([[f,400+5*f,210+.1*(f-12)**2] for f in range(24)])
        self.assertTrue(uninterrupted(points,12))
