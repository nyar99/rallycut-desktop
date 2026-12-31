# RallyCut 0.4.0 desktop preview

[Download RallyCut](https://rallycut.app/) · [Release notes](CHANGELOG.md)

A local tennis video editor for Mac and Windows. Record a singles match with a fixed camera behind the baseline. Use a writable folder with space for both temporary video and your export.

1. Extract the complete archive. On Mac open RallyCut.app. On Windows open the RallyCut folder and run RallyCut.exe. These previews lack trusted publisher signatures. If your device blocks the app, use the source instructions below.
2. First launch downloads FFmpeg from PyPI using the pinned imageio-ffmpeg 0.6.0 wheel. Allow a minute for setup. Pick your video when the file dialog opens. The editor opens in your default browser. Processing is local.
3. Choose **Review only** to remove dead time. New cuts include 3.5 seconds of padding after detected play. Check kept and skipped clips, adjust boundaries and save your project to continue later.
4. For optional scoring and shot analysis, choose a match format at the start or click **Enable scoring** later. Enter names, select the first server and choose each point winner to advance. Export writes an MP4 and CSV beside the recording. End the session from the editor.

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

### Shot details

For best results, use saved poses and synchronized camera audio. The first scan of a restored project analyzes the audio once. Use **Shot details** to toggle the overlay, choose mph or km/h, then select a shot and press **Replay shot**. **Speeds CSV** includes both units and timestamps in the original video. Near and far refer to the camera view at contact. Check **Shot details in MP4** to show the shot type and estimated speed at contact in the top right for up to 1.3 seconds after contact. **Scoreboard in MP4** independently controls the top left. Older projects with only average speeds need a rescan.

Preview and MP4 use the same independent checks. A clear stroke can appear without a speed, and a supported speed can appear without a stroke. If neither passes, no alert appears. Stroke checks use wrist visibility, swing direction and supporting ball or follow-through evidence. Speed checks allow observed-bounce fits and well-supported exchange fits with limited variation among plausible trajectories. These are heuristic filters, not calibrated probabilities. Older scans with saved poses are reassessed locally when opened.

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

**Timing only** is the least certain estimate. It uses two audio-supported contacts, recent player positions and assumptions about drag, bounce and contact height. It can appear even if the ball was invisible between contacts. A missed hit or a false impact can cause large errors. Timing-only and partial-flight estimates stay in the review list and CSVs. The shot list and CSVs identify the estimation method.

Both CSVs include all available estimates and a method column (`observed_bounce`, `exchange`, `partial` or `timing`). Only observed bounces have a bounce time and horizontal average. The hits file keeps unestimated contacts with blank speed fields.

### Experimental stroke review

Scan with poses loaded. Select a hit next to **Replay shot** to see its predicted type. The classifier compares the wrists to the hips before and after contact, accounts for the camera end, and checks the nearby ball track. Both players default to right-handed. Set left-handed players next to their names. If players use different hands and the camera ends have no player assignment, check the shot manually.

The first detected hit of a point clip defaults to **Serve**. Mark a false detection as **No hit** to move the default to the next hit. If the clip begins mid-rally, correct the opening shot manually. Clips marked **No point** use visual evidence alone. Speed checks are independent. A slice label describes a downward swing. The camera does not measure spin. A volley requires evidence that the incoming ball reached the player before bouncing. Short or obscured tracks may leave the volley unconfirmed. A slice volley carries both labels. **Unclear** indicates weak evidence.

Choose a correction beside the hit list, or choose **No hit** for a false detection. Choose **Auto** to undo a correction. Save the project to retain edits. A rescan carries an edit forward only to the same end within two frames. **Hits CSV** includes the original prediction, correction and resulting label. Corrections override automatic overlay labels. **Unclear** hides the type. **No hit** hides the entire alert. Scores and stored speed estimates stay unchanged.

## Score inference (experimental)

For video-only inference, set the match format and first server, let pose tracking finish and choose **Scan all**. Under **Score settings**, leave the final score blank and choose **Infer score**. Use a recording from the start of play with one attempt per clip. Check any skipped footage first.

The editor compares normal changeovers with staying at the same ends throughout. It checks right and left service positions, including repeated attempts after a fault and either side on a no-ad deciding point. Each manual selection updates both the likely changeovers and the remaining winner estimates. A previously automatic clip can return to review if its confidence falls. Review short serves and the inferred set boundary before exporting. The editor supports up to two sets for inference. Exclude separate practice tiebreaks.

### Using a known result

Use a fixed baseline view and one rally per clip. Select the match format and first server, load poses and scan the ball across the match. Open **Score settings**, enter the result with Player A first in every set and select **Infer score**. Enter one or two completed sets such as `6-2 6-3`, or a set stopped at 6–6 with an optional partial tiebreak such as `6-6(2-1)`. Exclude separate post-match tiebreaks. Choose a numeric tiebreak target for a completed 7–6 set.

RallyCut estimates serving end and court side from player positions, then checks the last tracked flight for bounce, line and net evidence. It compares possible scoring histories against the result, service rotation and changes of ends. The estimates are uncalibrated. Check ambiguous bounces, incomplete tracks and missing points.

- At 95% or higher, a prediction that agrees with the best sequence appears as A* or B* in the queue. Click to override. The editor skips these clips while scoring.
- At 75% or higher, confirm or change the suggested winner. Otherwise select a winner, **No point**, or enter a sequence for multiple points.
- Each decision recalculates the remaining predictions. **Find unscored** jumps to the next unresolved clip. Review any score conflicts before export.
- Projects save your decisions and the result separately. Automatic picks are recalculated on reopen and included in scoreboard export. **Turn off** returns to manual scoring and leaves your decisions in place.

### Rally endings

**Scan clip** and **Scan all** search the last three seconds again at 1920 × 1080 when a court is detected. This includes up to 0.8 seconds after the cut for analysis only. The extra footage stays out of the exported clip. Rescan older projects to add these tracks and save the project to retain them.

The model checks whether a bounce falls on the opposite side of the net, estimates its distance from the lines and looks for a second bounce. It uses player movement to find missed contacts, slowed chases and possible unsuccessful swings. These are estimates from a single camera. A hidden bounce or missed return can change the inferred winner.

### Local rally classifier

Let pose tracking finish, check the cuts and choose **Scan all**. **Rally classifier on** indicates the local model ran for a clip. In **Score settings** enter the result with A first and select **Infer score** after setting the match rules and first server. The classifier count shows coverage. Leave the result blank if unknown. Clips without court calibration, player tracks or a current ending scan use the available fallback evidence. Rescan extended clips.

The bundled model uses 24 features and was fitted on 171 points from two recordings. All processing is local. A new recording may differ in lighting, viewing angle or playing style. Verify automatic picks before exporting. Your manual selections take priority and do not retrain the bundled model.

### Missed serves

Each serve has its own clip. Press **Fault** on a missed first serve to keep it and play the next clip without changing the score. Press **Fault** on the next clip to award the receiver one point, or choose the rally winner. Set **First server** for automatic rotation. If the server is unknown, the editor asks who served. **Advanced → No point** keeps a clip without marking a fault.

**Scan all** enables serve-sequence hints. The editor checks adjacent attempts from the same end and service side for a net stop or a bounce outside the diagonal service box. A detected return or a longer rally prevents a double-fault suggestion. A close out call also needs evidence that the next serve switched sides. The hints use the available tracks and can miss lets or clipped serves. They leave the clips separate and require confirmation with **Fault**. The sequence weights are heuristics, not calibrated probabilities.
