"""Project pose persistence and net-distance coverage."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import app
import pose_archive


class PoseArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tracks = np.zeros((18, 2, 56), np.float32)
        # Net y=180, near feet at y=195, far feet at y=155.
        self.tracks[:, 0, :5] = [300, 145, 40, 100, .8]
        self.tracks[:, 1, :5] = [200, 125, 30, 60, .75]

    def test_embedded_poses_reload_without_detection(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, 'info', return_value=(3, True)):
            plan = Path(tmp) / 'review.rallyedit'
            source = Path(tmp) / 'match.mov'
            data = dict(source=source.name, version=1, duration=3, clips=[[0, 2]],
                        poses=pose_archive.encode(self.tracks, 50), accepted=[0])
            plan.write_text(json.dumps(data))
            project = app.restore_edit(plan, source, Path(tmp))
            np.testing.assert_array_equal(project.tracks, self.tracks)
            self.assertEqual(project.state['net'], 50)
            self.assertEqual(project.state['coverage'], [100, 100])
            self.assertEqual(project.state['accepted'], [0])

    def test_gap_uses_only_last_second_of_original_clip(self):
        self.tracks[:6] = 0
        self.tracks[12:] = 0
        self.assertEqual(pose_archive.finish(self.tracks, 50, 0, 2), [6, 6, 15, 6, 25])
        self.assertEqual(pose_archive.finish(self.tracks, 50, 0, 3), [6, 0, None, 0, None])

    def test_short_or_sparse_track_is_unknown(self):
        self.tracks[8:, 1, 4] = .2
        self.assertEqual(pose_archive.finish(self.tracks, 50, 1, 2), [6, 6, 15, 2, None])
        self.assertEqual(pose_archive.finish(self.tracks, 50, 1.667, 2), [2, 2, None, 0, None])

    def test_invalid_timing_or_size(self):
        record = pose_archive.encode(self.tracks, 50)
        for field, value in [('frames', 17), ('frames', 19), ('rate', 1), ('net', 100)]:
            with self.assertRaises(ValueError):
                pose_archive.decode({**record, field: value}, 3)
