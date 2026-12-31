"""Regression checks using only synthetic player coordinates and temporary files."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import app
import detect
from pointplay import suggest_points


def pose_track():
    frames = np.zeros((120, 2, 56), dtype=np.float32)
    near = frames[:, 0]
    near[:, :5] = [200, 240, 36, 100, .96]
    joints = near[:, 5:].reshape(len(near), 17, 3)
    joints[:] = [200, 230, .98]
    joints[:, 9:11, 1] = 265
    joints[:, 11:13, 1] = 250
    joints[:, 15:17, 0] = [195, 205]
    joints[:, 15:17, 1] = 290
    return frames, joints


class ExtensionTests(unittest.TestCase):
    def test_restore_review_only_keeps_original_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, 'info', return_value=(20, True)):
            plan = Path(tmp) / 'review.rallyedit'
            source = Path(tmp) / 'match.mov'
            data = dict(source=source.name, duration=20, version=1, clips=[[2, 5], [7, 9]],
                        current=1, position=7, accepted=[0], rules=dict(anchors=[], reviewOnly=True))
            plan.write_text(json.dumps(data))
            state = app.restore_edit(plan, source, Path(tmp)).state
            self.assertEqual(state['initial'], data['clips'])
            for field in ('rules', 'current', 'position', 'accepted'):
                self.assertEqual(state[field], data[field])

    def test_restore_extensions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, 'info', return_value=(20, True)):
            plan = Path(tmp) / 'review.rallyedit'
            source = Path(tmp) / 'match.mov'
            data = dict(source=source.name, duration=20, version=1, clips=[[2, 8]])

            def restore():
                plan.write_text(json.dumps(data))
                return app.restore_edit(plan, source, Path(tmp)).state['extensions']

            self.assertEqual(restore(), [])
            data['extensions'] = [[0, [3, 7]]]
            self.assertEqual(restore(), data['extensions'])
            for invalid in ([[1, [3, 7]]], [[0, [1, 7]]], [[0, [3, 9]]], [[0, [7, 3]]]):
                data['extensions'] = invalid
                with self.assertRaises(ValueError):
                    restore()


class ScoreTests(unittest.TestCase):
    def test_restore_decisions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, 'info', return_value=(20, True)):
            plan = Path(tmp) / 'review.rallyedit'
            source = Path(tmp) / 'match.mov'
            data = dict(source=source.name, duration=20, version=1, clips=[[2, 8], [10, 12]],
                        accepted=[0], winners=['A', ''], rules=dict(anchors=[10], two=True))

            def restore():
                plan.write_text(json.dumps(data))
                return app.restore_edit(plan, source, Path(tmp)).state

            self.assertEqual(restore()['winners'], ['A', ''])
            self.assertEqual(restore()['rules'], data['rules'])
            for invalid in (['A'], ['A', 'B'], ['X', '']):
                data['winners'] = invalid
                with self.assertRaises(ValueError):
                    restore()


class PointPlayTests(unittest.TestCase):
    def test_initial_scan_mode(self):
        for audio in (True, False):
            for tracked in (True, False):
                with self.subTest(audio=audio, tracked=tracked), patch.object(
                    app, 'info', return_value=(20, audio)
                ), patch.object(app, 'impacts', return_value=(np.array([]), np.array([]))), \
                    patch.object(app, 'motion'), \
                    patch.object(app, 'suggest_points', return_value=[[2, 5]]) as points, \
                    patch.object(app, 'suggest', return_value=[[1, 9]]) as basic:
                    project = app.Project(Path('match.mov'), Path('.'))
                    if tracked:
                        project.frames = [1]
                        project.tracks, _ = pose_track()
                        project.poses = object()
                    with patch.object(app.players, 'scan', return_value=project.frames), patch.object(project, 'assign'):
                        project.scan()
                    self.assertEqual(project.state['mode'], 'points' if tracked else ('both' if audio else 'motion'))
                    self.assertEqual(project.state['initial'], [[2, 5]] if tracked else [[1, 9]])
                    self.assertEqual(points.called, tracked)
                    self.assertEqual(basic.called, not tracked)

    def test_default_padding_for_new_cuts(self):
        with patch.object(app, 'info', return_value=(20, True)):
            project = app.Project(Path('match.mov'), Path('.'))
        project.features = (np.array([8.]), np.array([32.]), np.zeros(120))
        self.assertEqual(project.detect_cuts()[1], [[5.5, 11.667]])
        project.tracks, joints = pose_track()
        project.poses = object()
        joints[48:51, 9, 1] = 205
        cuts = project.detect_cuts()[1]
        raw = suggest_points(project.tracks, *project.features[:2], 20, tail=0)
        self.assertEqual(len(cuts), 1)
        self.assertAlmostEqual(cuts[0][1] - raw[0][1], 3.5)

    def test_walking_past_one_loud_noise(self):
        frames, joints = pose_track()
        shift = np.arange(len(frames)) * .8
        frames[:, 0, 0] += shift
        joints[:, :, 0] += shift[:, None]
        cuts = suggest_points(frames, np.array([8.]), np.array([32.]), 20)
        self.assertEqual(cuts, [])

    def test_two_serves_with_a_long_reset(self):
        frames, joints = pose_track()
        for i in (18, 90):
            joints[i:i+3, 9, 1] = 205
        cuts = suggest_points(frames, np.array([3., 15.]), np.array([30., 30.]), 20)
        self.assertEqual(len(cuts), 2)
        for (start, end), t in zip(cuts, (3., 15.)):
            self.assertLess(start, t)
            self.assertGreater(end, t)
        self.assertLess(cuts[0][1], 9)
        self.assertGreater(cuts[1][0], 9)

    def test_no_tracks(self):
        with self.assertRaisesRegex(ValueError, "tracking"):
            suggest_points(None, np.array([]), np.array([]), 20)


class EditTests(unittest.TestCase):
    def test_merge_and_clamp(self):
        self.assertEqual(detect.combine([[7, 11], [-1, 2], [3, 5]], 10, 1),
                         [[0, 5], [7, 10]])

    def test_invalid_export_ranges(self):
        for clips in ([], [[3, 2]], [[1, 11]], [[-1, 4]]):
            with self.subTest(clips=clips), self.assertRaises(ValueError):
                app.validate(clips, 10)

    def test_recovery_rejects_changed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "test.mov"
            source.write_bytes(b"original")
            with patch.object(app, "is_hlg", return_value=False), \
                    patch.object(app, "encode_section", side_effect=OSError("interrupted")):
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    app.export(source, [[0, 2]], True, lambda *_: None)
            job = next(Path(tmp).glob("rally-*/Resume.rallycut"))
            source.write_bytes(b"changed recording")
            with self.assertRaisesRegex(ValueError, "changed"):
                app.resume(job)


if __name__ == "__main__":
    unittest.main()


class ServeRecoveryTests(unittest.TestCase):
    def test_sparse_far_serve_needs_correlated_audio(self):
        tracks = np.zeros((120,2,56))
        far = tracks[29,1]
        far[:5] = [304,125,12,36,.34]
        joints = far[5:].reshape(17,3)
        joints[[5,6]] = [304,116,.9]
        joints[9] = [304,112,.85]
        reviews=[]
        self.assertEqual(suggest_points(tracks,np.array([5.]),np.array([16.]),20),[])
        result=suggest_points(tracks,np.array([5.,5.4]),np.array([16.,13.]),20,serve_reviews=reviews)
        self.assertEqual(result,[[2.75,8.5]])
        self.assertEqual(reviews,result)
