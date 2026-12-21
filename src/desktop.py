"""Desktop launcher for RallyCut."""
import sys
import subprocess
from pathlib import Path

def notify(message):
    if sys.platform == 'darwin':
        subprocess.run(['/usr/bin/osascript','-e','on run argv','-e','display dialog (item 1 of argv) with title "RallyCut" buttons {"OK"} default button "OK"','-e','end run',message])
    else:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, 'RallyCut', 0)

def start():
    if sys.platform == 'win32':
        # Avoid opening a console for every FFmpeg invocation.
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        class WindowlessProcess(subprocess.Popen):
            def __init__(self,*args,**kwargs):
                kwargs.setdefault('creationflags',subprocess.CREATE_NO_WINDOW)
                super().__init__(*args,**kwargs)
        subprocess.Popen = WindowlessProcess
    if getattr(sys, 'frozen', False) and '--check' not in sys.argv:
        from media import executable
        executable(lambda: notify('RallyCut will download FFmpeg from PyPI for local video processing. The file picker will open when setup finishes. Your video stays on your computer.'))
    import app
    if '--check' in sys.argv:
        import selfcheck
        selfcheck.check()
        return
    app.main()

if __name__ == '__main__':
    try:
        start()
    except Exception as exc:
        if '--check' in sys.argv:
            import traceback
            Path('check-error.txt').write_text(traceback.format_exc(),encoding='utf-8')
            sys.exit(1)
        notify('Could not open RallyCut. The first launch needs an internet connection for FFmpeg.\n\n' + str(exc)[:800])
        sys.exit(1)
