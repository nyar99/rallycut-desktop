import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from ending_model import score_signals
from ending_weights import WEIGHTS


class ClassifierTests(unittest.TestCase):
    def setUp(self):
        self.pose = np.zeros((36,2,56))
        self.ball = dict(court={'matrix': [[10,0,480],[0,10,300],[0,0,1]]},
                         origin=0, hits=[], paths=[], endPaths=[])

    def test_neutral_and_no_label_input(self):
        self.assertEqual(len(WEIGHTS),24)
        result = score_signals(self.ball,self.pose,5)
        self.assertEqual(result['model'],'ending-v1')
        self.assertEqual(result['nearWin'],.5)
        self.ball.update(winner='A',reviewedEnding='out')
        self.assertEqual(result,score_signals(self.ball,self.pose,5))

    def test_old_partial_and_missing_pose(self):
        for key in ('endPaths','court'):
            old = self.ball.copy()
            del old[key]
            self.assertNotIn('model',score_signals(old,self.pose,5))
        self.assertNotIn('model',score_signals(self.ball,None,5))
        self.assertNotIn('model',score_signals(dict(self.ball,partial=True),self.pose,5))

    def test_contact_changes_estimate(self):
        self.ball['hits']=[dict(frame=111,end='near',audio=True)]
        p = score_signals(self.ball,self.pose,5)['nearWin']
        self.assertNotEqual(p,.5)
        self.ball['hits'][0]['end']='far'
        self.assertAlmostEqual(score_signals(self.ball,self.pose,5)['nearWin'],1-p)
