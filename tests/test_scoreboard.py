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

    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'sample.mp4'
            path.touch()
            with patch.object(app,'is_hlg',return_value=False),patch.object(app,'encode_section',side_effect=RuntimeError('stop')):
                with self.assertRaises(RuntimeError):
                    app.export(path,[[0,1]],False,lambda *_:None,cards=[self.card,self.final])
            job=next(Path(tmp).glob('rally-*/Resume.rallycut'))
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
                           cards=[self.card,self.card,self.final])
            duration,audio=detect.info(out)
            self.assertAlmostEqual(duration,1.7,delta=.1)
            self.assertFalse(audio)
