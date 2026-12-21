# RallyCut desktop preview

A local tennis video editor for Mac and Windows. Record a singles match with a fixed camera behind the baseline. Use a writable folder with space for both temporary video and your export.

1. Extract the complete archive. On Mac open RallyCut.app. On Windows open the RallyCut folder and run RallyCut.exe. These previews lack trusted publisher signatures. If your device blocks the app, use the source instructions below.
2. First launch downloads FFmpeg from PyPI using the pinned imageio-ffmpeg 0.6.0 wheel. Allow a minute for setup. Pick your video when the file dialog opens. The editor opens in your default browser. Processing is local.
3. Review the suggested cuts and check skipped footage. Choose your match format, then select the point winner to advance. Adjust the clip boundaries as needed. Save your project to continue later.
4. Enter names, select the first server and enable the scoreboard if desired. Export writes an MP4 and CSV beside the recording. End the session from the editor.

Use only your own trusted projects. Save files can include full-session pose data. Keep these files private. Cut detection can miss short points. Scores depend on your selections. This preview excludes experimental model training and ball scanning.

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
