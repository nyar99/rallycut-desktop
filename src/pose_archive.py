"""Portable pose tracks and descriptive, image-space measurements at cut ends."""
import base64
import zlib

import numpy as np

import players
from detect import RATE


def encode(tracks, net):
    raw = np.asarray(tracks, dtype='<f4').tobytes()
    return dict(format='f32le-zlib-v1', rate=RATE, frames=len(tracks), net=net,
                model=players.SHA256, data=base64.b64encode(zlib.compress(raw, 3)).decode('ascii'))


def decode(record, duration):
    count, net = record['frames'], record['net']
    if (record['format'] != 'f32le-zlib-v1' or record['rate'] != RATE
            or type(count) is not int or count <= 0 or abs(count-duration*RATE) > RATE
            or type(net) not in (int, float) or not 20 <= net <= 80):
        raise ValueError('Pose timing or net position does not match this recording.')
    # Never load pickled objects or decompress more than the recording could contain.
    expected = count * 2 * 56 * 4
    stream = zlib.decompressobj()
    raw = stream.decompress(base64.b64decode(record['data'], validate=True), expected+1)
    if len(raw) != expected or not stream.eof or stream.unused_data:
        raise ValueError('Invalid pose data length.')
    tracks = np.frombuffer(raw, dtype='<f4').reshape(count, 2, 56)
    if not np.isfinite(tracks).all() or np.max(np.abs(tracks)) > 100000:
        raise ValueError('Invalid pose coordinates.')
    return tracks, net


def finish(tracks, net, start, end):
    """Median vertical gap to the estimated net line in the last second of play."""
    # Detection cuts are rounded to milliseconds. Use half a millisecond of tolerance.
    first = max(0, int(np.ceil((max(start, end-1)-.0005)*RATE)))
    last = int(np.ceil((end-.0005)*RATE))
    window = tracks[first:last]
    result = [len(window)]
    for side in (0, 1):
        rows = window[:, side]
        valid = rows[rows[:, 4] >= .32]
        gap = None
        if len(valid) >= 3:
            gap = round(float(np.median(np.abs(players.feet(valid)-3.6*net))), 2)
        result.extend([len(valid), gap])
    return result
