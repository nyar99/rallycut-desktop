"""Hit timing, short gap recovery, and speed-independent contact review."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import ball_tracker
import contacts
import refine_ball
from test_shot_speed import recording


class ContactTests(unittest.TestCase):
    def test_contact_with_no_visible_bounce(self):
        paths,layout,tracks,origin,audio = recording(0)
        # A return has a sharp turn but leaves frame before the bounce.
        path=paths[0][:15]
        _,x,y=path[0]
        incoming=[[30-i,x+9*i,y+4*i] for i in range(10,0,-1)]
        tracks[6:,0,32]=280
        tracks[5,0,32]=190
        tracks[:,0,[22,34]]=.95
        ball=dict(paths=[incoming,path],frames=50,observed=25,origin=origin,court=layout)
        result=ball_tracker.analyze_hits(ball,tracks,audio,{})
        self.assertEqual(result['speeds'],[])
        self.assertEqual(len(result['hits']),1)
        self.assertEqual(result['hits'][0]['end'],'near')
        self.assertLessEqual(abs(result['hits'][0]['frame']-30),2)

    def test_translation_alone_is_not_a_swing(self):
        rows=np.ones((4,56))
        rows[:,3]=100
        rows[:,5::3]+=np.arange(4)[:,None]*8
        self.assertEqual(contacts.movement(rows),0)
        rows[2,32]+=40
        self.assertGreater(contacts.movement(rows),.8)

    def test_single_peak_cannot_extend_track(self):
        paths=[[[i,200+4*i,230] for i in range(6)]]
        candidates={6:[(150,224,230)]}
        self.assertEqual(refine_ball.extend(paths,candidates),paths)
        candidates[7]=[(140,228,230)]
        refined=refine_ball.extend(paths,candidates)
        self.assertEqual(len(refined[0]),8)
        self.assertEqual(len(paths[0]),6)

    def test_high_resolution_mapping(self):
        src=np.zeros((1080,1920),np.uint8)
        frame=src.copy()
        frame[456:464,396:404]=220
        peaks=refine_ball.peaks(src,frame,src,[(200,230,20)])
        self.assertEqual(peaks[0][1:],(200,230))

    def test_empty_tracks(self):
        self.assertEqual(contacts.detect_hits([],None,0,30,None),[])
        self.assertEqual(refine_ball.windows([],[],0),{})
