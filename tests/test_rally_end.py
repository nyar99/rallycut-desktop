import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rally_end import bounces, outcome, reaction, candidates

COURT = {'matrix': [[10,0,480],[0,10,300],[0,0,1]]}


def arc(frame, depth, x=480):
    return [[frame+i,x+3*i,300+10*depth-5*abs(i)] for i in range(-3,4)]


class EndTest(unittest.TestCase):
    def result(self, paths):
        ball = dict(origin=0, court=COURT, hits=[dict(frame=30,end='near')],
                    endPaths=paths, paths=[])
        return outcome(ball,None,3,.5,'no terminal contact')

    def test_out_and_double(self):
        self.assertLess(self.result([arc(60,-14)])[0],.5)
        self.assertEqual(self.result([arc(55,-6),arc(75,-10)]),(.93,'two bounces'))
        self.assertEqual(self.result([arc(48,1)])[1],'short of net')

    def test_ignore_racket_and_late_motion(self):
        self.assertEqual(self.result([arc(32,-5),arc(110,-5)])[0],.5)
        p=arc(55,-6)
        for t in p[4:]:
            t[1]=960-t[1]
        self.assertEqual(bounces([p],COURT,30,80),[])

    def test_pose_quality(self):
        tracks=np.zeros((24,2,56))
        self.assertEqual(reaction(tracks,0,45,0,COURT,[0,9]),'')
        tracks[:,0,:5]=[340,210,32,80,.9]
        self.assertEqual(reaction(tracks,0,45,0,COURT,[0,9]),'passed receiver')

    def test_peak(self):
        still=np.zeros((48,48),'uint8')
        move=still.copy()
        move[10:16,20:26]=211
        self.assertFalse(candidates(move,move,move))
        self.assertEqual(candidates(still,move,still)[0][1:],(11.5,6.5))
