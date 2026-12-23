# RallyCut desktop preview

A local tennis video editor for Mac and Windows. Record a singles match with a fixed camera behind the baseline. Use a writable folder with space for both temporary video and your export.

1. Extract the complete archive. On Mac open RallyCut.app. On Windows open the RallyCut folder and run RallyCut.exe. These previews lack trusted publisher signatures. If your device blocks the app, use the source instructions below.
2. First launch downloads FFmpeg from PyPI using the pinned imageio-ffmpeg 0.6.0 wheel. Allow a minute for setup. Pick your video when the file dialog opens. The editor opens in your default browser. Processing is local.
3. Review the suggested cuts and check skipped footage. Choose your match format, then select the point winner to advance. Adjust the clip boundaries as needed. Save your project to continue later.
4. Enter names, select the first server and enable the scoreboard if desired. Export writes an MP4 and CSV beside the recording. End the session from the editor.

Use only your own trusted projects. Save files can include full-session pose data. Keep these files private. Cut detection can miss short points. Scores depend on your selections. Model training is separate from this preview.

## Court and ball review

Choose **Scan clip** or **Scan all** to analyze kept clips up to 60 seconds each. Stop a batch after the current clip. Save the project when scanning finishes. Rescan after extending a clip. Scans replace previous ball tracks and return markers for the scanned clips.

**Court** shows the estimated singles court in turquoise. Each clip needs a fixed view from behind the baseline with the near baseline, sidelines and service lines visible. The calibration maps points on the court surface to metres. Airborne ball positions require additional assumptions.

**Ball trail** marks detections in yellow. **First flight** replays the first track. The percentage counts frames with detections at 30 fps, including false positives. Players and racquets can confuse the tracker, especially at the far end. The overlays are for review only and do not affect scoring or MP4 exports.

When player poses are available, scans automatically use the player boxes and wrist positions to reduce false trails on clothing and racquets. Wrist proximity estimates racquet reach. The app does not identify the racquet itself. A ball can still cross a player during a hit. If a pose is missing or unreliable, the tracker uses visual evidence and motion. Rescan older projects to apply the filter.

The local detector uses a small patch classifier trained on another match. The six arrays in `src/ball_weights.npz` contain feature normalization and two dense layers. The tracker links moving candidates by velocity and leaves gaps for missing observations.

## Experimental hit detection and shot speeds

Run **Scan clip** or **Scan all** to update older projects. The detector combines impact sounds, player poses, wrist motion, ball direction changes and the timing of alternating singles shots. It can mark a hit without a visible bounce. **Replay shot** works for both measured shots and entries labeled **hit only**. **Hits CSV** includes the camera end, source time and optional speed. **Speeds CSV** includes only estimated speeds. Save the project after scanning.

The first pass tracks at 960 × 540. A second pass examines small regions at 1920 × 1080 around track gaps near potential hits. That is native resolution for 1080p video. Scaling lower-resolution footage cannot restore missing detail. A recovered trail needs at least two observations consistent with its motion. The extra decoding takes time. Shadows, players outside the frame, weak sounds, rapid volleys and changeovers can cause missed or extra contacts.

### Speed overlays

For best results, use saved poses and synchronized camera audio. The first scan of a restored project analyzes the audio once. Use **Shot speed** to toggle the overlay, choose mph or km/h, then select a shot and press **Replay shot**. **Speeds CSV** includes both units and timestamps in the original video. Near and far refer to the camera view at contact. Check **Shot speed in MP4** to show the estimated off-racquet speed in the top right for up to 1.3 seconds after contact. **Scoreboard in MP4** independently controls the top left. Older projects with only average speeds need a rescan.

The readout estimates the 3D speed immediately after contact. It fits a quadratic drag model for horizontal travel and estimates vertical acceleration including gravity and spin effects. It compares possible contact times within two frames and differentiates the fitted 3D trajectory at contact. Ambiguous fits and shots with limited early observations are omitted. The CSV also includes the horizontal average to the first bounce in separate columns. The estimator uses impact audio adjusted for estimated microphone distance, the hitter’s stance, court geometry and a smooth flight fit. It assumes a centered camera behind the baseline, contact slightly in front of the hitter, and a microphone near the camera. An incorrect player position, an unrelated sound, lens distortion or a missed bounce can bias the result. Short or unclear flights may have no estimate. Speeds have not been validated against radar.

## Run from source

Use a virtual environment with Python 3.12 on macOS or Windows. From the repository directory run the following commands.

```
python -m pip install --only-binary=:all: --require-hashes -r src/requirements.txt
python src/app.py --check
python src/app.py
```

To package, install PyInstaller 6.16.0 and run `python build.py` from a fresh checkout on the target OS. The included workflow runs tests on Apple silicon, Intel Mac and Windows x64. The packaged self-test exercises real pose inference, HDR conversion, preview and MP4 export with a synthetic video.

## License and provenance

Copyright 2026 RallyCut contributors. Distributed under GNU AGPL version 3, without warranty. See LICENSE. The complete application source and build instructions are in this release repository. Third-party components retain their own licenses.

The bundled [YOLOv8n-pose ONNX file](https://huggingface.co/Xenova/yolov8n-pose/blob/main/onnx/model.onnx) is Xenova's conversion of [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) under AGPL-3.0, included unchanged. Model SHA-256 is 04f6d2416266f2aba6c5ba8b26de33ed9eba3279f972ac02e33f9f1366547586.

Python, NumPy and ONNX Runtime are packaged with their notices. FFmpeg is obtained separately from [imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/0.6.0/). See [FFmpeg licensing](https://ffmpeg.org/legal.html). No match footage or personal projects are included.

### Reconstructed speeds

When a bounce is obscured, RallyCut tries to fit the visible ball path using court geometry, the hitter’s position and several possible drag rates and bounce locations. An **Exchange fit** also uses the next opposing contact. A **Partial flight** uses the available arc alone. RallyCut drops bounce anchors that overlap the next detected contact.

**Timing only** is the least certain estimate. It uses two audio-supported contacts, recent player positions and assumptions about drag, bounce and contact height. It can appear even if the ball was invisible between contacts. A missed hit or a false impact can cause large errors. Uncheck **Timing estimates** to hide these values in the preview and MP4. The preview and MP4 show only the speed and unit. The shot list and CSVs identify the estimation method.

Both CSVs include all available estimates and a method column (`observed_bounce`, `exchange`, `partial` or `timing`). Only observed bounces have a bounce time and horizontal average. The hits file keeps unestimated contacts with blank speed fields.
