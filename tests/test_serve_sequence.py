"""Synthetic camera tracks for serve-sequence features."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from serve_sequence import observe


class ServeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.ball = dict(court={'matrix': [[25,0,480],[0,8,300],[0,0,1]]},
                         hits=[dict(end='near',frame=42)], paths=[[[42,500,90]]])
        self.pose = dict(serverNear=.9,even=.9)

    def test_diagonal_box(self):
        for x,y,inside in [(-2,-5,True),(-2,-7,False),(2,-4,False),(-5,-3,False)]:
            with patch('serve_sequence.bounces',return_value=[(59,(x,y))]):
                s=observe(self.ball,self.pose,4)
                self.assertEqual(s['margin']>0,inside)
        self.ball['hits'].append(dict(end='far',frame=72))
        self.assertTrue(observe(self.ball,self.pose,4)['returned'])
        self.assertIsNone(observe(dict(self.ball,partial=True),self.pose,4))

    def test_lost_far_contact(self):
        toss=[[20+i,500,180-4*i] for i in range(10)]
        flight=[[38+i,500-4*i,150+6*i] for i in range(25)]
        self.ball.update(hits=[],paths=[toss,flight])
        s=observe(self.ball,dict(serverNear=.5,even=.5),4)
        self.assertFalse(s['near'])
        self.assertFalse(s['right'])
        self.assertTrue(s['net'])
        self.ball['paths']=[flight]
        self.assertIsNone(observe(self.ball,dict(serverNear=.5,even=.5),4))
