import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import app
import scoreboard
import detect


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.card=dict(caption='SET 1',names=['SAM','TAYLOR'],points=['AD','40'],games=['3','1'],serve='A')
        self.final=dict(self.card,games=['4','1'],points=['0','0'],serve='B')

    def test_invalid(self):
        for bad in [[],[None],[dict(self.card,serve='X')],[dict(self.card,names=["a':x=1",'B'])]]:
            with self.assertRaises(ValueError):scoreboard.validate_cards(bad,1)

    def test_speed_alert_has_only_value_and_unit(self):
        for unit in ('mph', 'km/h'):
            overlay = scoreboard.speed_overlay([[0, 1, 100]], unit)
            self.assertEqual(overlay.count('drawtext='), 1)
            self.assertIn(f"text='100 {unit}'", overlay)

    def test_type_only_and_combined_alerts(self):
        rows = [[0, .4, None, 'Serve'], [.4, 1, 50, 'Backhand slice volley']]
        scoreboard.validate_speeds(dict(unit='mph',rows=[rows]),[[0,1]])
        overlay = scoreboard.speed_overlay(rows,'mph')
        self.assertEqual(overlay.count('drawtext='), 3)
        for label in ('Serve','Backhand slice volley','50 mph'):
            self.assertIn(f"text='{label}'",overlay)
        for row in ([0,1,None], [0,1,None,''], [0,1,42,"Serve':x=0"], [0,1,42,[]]):
            with self.assertRaises(ValueError):
                scoreboard.validate_speeds(dict(unit='mph',rows=[[row]]),[[0,1]])

    def test_speed_intervals(self):
        for rows in ([[0,.9,55],[.7,1,60]],[[0,1.1,50]],[[0,.5,'70']],[[0,.5,-10]]):
            with self.assertRaises(ValueError):
                scoreboard.validate_speeds(dict(unit='mph',rows=[rows]),[[0,1]])
        with self.assertRaises(ValueError):
            scoreboard.validate_speeds(dict(unit='other',rows=[[]]),[[0,1]])

    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'sample.mp4'
            path.touch()
            speeds=dict(unit='mph',rows=[[[.1,.8,52]]])
            with patch.object(app,'is_hlg',return_value=False),patch.object(app,'encode_section',side_effect=RuntimeError('stop')):
                with self.assertRaises(RuntimeError):
                    app.export(path,[[0,1]],False,lambda *_:None,cards=[self.card,self.final],speeds=speeds)
            job=next(Path(tmp).glob('rally-*/Resume.rallycut'))
            self.assertEqual(json.loads(job.read_text())['speeds'],speeds)
            self.assertEqual(json.loads(job.read_text())['cards'],[self.card,self.final])

    def test_names(self):
        scoreboard.validate_cards([dict(self.card,names=['O’NEIL','ANDRÉ'])],1)
        self.assertEqual(scoreboard.name_size('TAYLOR'),26)
        self.assertLessEqual(scoreboard.name_size('W'*12)*12,140)

    def test_real_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'score.mp4'
            detect.run('-f','lavfi','-i','color=c=white:s=640x360:r=30:d=2',
                       '-c:v','libx264','-pix_fmt','yuv420p',path)
            out=app.export(path,[[0,.7],[1,2]],False,lambda *_:None,
                           cards=[self.card,self.card,self.final],
                           speeds=dict(unit='km/h',rows=[[],[[.1,.5,90,'Backhand slice volley'],[.5,.9,None,'Serve']]]))
            duration,audio=detect.info(out)
            self.assertAlmostEqual(duration,1.7,delta=.1)
            self.assertFalse(audio)
