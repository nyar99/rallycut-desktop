"""Court geometry and trajectory regression tests without match data."""
import sys
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import court
import ball_tracker


class TrackingTests(unittest.TestCase):
    def test_no_court(self):
        self.assertIsNone(court.fit(np.zeros((540,960),'u1')))

    def test_singles_with_alleys(self):
        corners = np.float32([[380,270],[580,270],[100,400],[860,400]])
        H = cv.getPerspectiveTransform(np.float32(court.LINES[:2]).reshape(4,2),corners)
        image = np.full((540,960),60,'u1')
        alleys = [[[x,-court.BASE],[x,court.BASE]] for x in (-5.485,5.485)]
        for a,b in court.project(H,court.LINES+alleys).round().astype(int):
            cv.line(image,a,b,230,2,cv.LINE_AA)
        layout = court.fit(image)
        self.assertIsNotNone(layout)
        np.testing.assert_allclose(np.array(layout['lines'][:2]).reshape(4,2),corners,atol=8)
        np.testing.assert_allclose(court.ground(layout,layout['lines']),court.LINES,atol=.02)

    def test_gap_and_clutter(self):
        rows = [[(.99,420,245),(.95,300+7*i,200+i)] for i in range(30)]
        for i in (4,12,13,14,15,16):
            rows[i] = []
        paths = ball_tracker.link(rows,None)
        self.assertEqual(len(paths),2)
        self.assertEqual([f for p in paths for f,x,y in p],[i for i,r in enumerate(rows) if r])
        self.assertTrue(all(x==300+7*f for p in paths for f,x,y in p))

    def test_isolated_candidates(self):
        self.assertEqual(ball_tracker.link([[(.99,20*i,240)] for i in range(4)],None),[])

    @staticmethod
    def poses():
        tracks = np.zeros((18,2,56),np.float32)
        # A player at (300,240) with a wrist at (360,240) in ball coordinates.
        tracks[6:12,0,:5] = [200,160,60,100,.9]
        tracks[6:12,0,32:35] = [240,160,.8]
        return tracks

    def test_body_and_wrist_clutter(self):
        for center in (300,390):
            rows = [[(.99,center-15+3*i,240,.28)] for i in range(11)]
            self.assertTrue(ball_tracker.link(rows,None))
            self.assertFalse(ball_tracker.link(rows,None,self.poses(),1))
            self.assertTrue(ball_tracker.link(rows,None,self.poses(),2))

    def test_crossing_at_contact(self):
        rows = [[(.96,200+12*i,240,.18)] for i in range(22)]
        paths = ball_tracker.link(rows,None,self.poses(),1)
        self.assertEqual([f for path in paths for f,x,y in path],list(range(22)))

    def test_pose_gap_and_low_confidence(self):
        tracks = self.poses()
        tracks[7:10,0,4] = .1
        rows = [[(.95,300,240,.28)] for _ in range(30)]
        risks = ball_tracker.pose_risks(rows,tracks,1)
        self.assertTrue(risks[2])
        self.assertFalse(any(risks[5:20]))
        self.assertTrue(risks[22])
        self.assertFalse(any(ball_tracker.pose_risks(rows,tracks,3)))

    def test_isolated_ball_over_player(self):
        rows = [[(.98,280+3*i,240,.015)] for i in range(13)]
        self.assertTrue(ball_tracker.link(rows,None,self.poses(),1))
