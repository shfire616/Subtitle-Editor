import sys
import os

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

def setup_environment():
    """
    Sets up environment variables for bundled binaries (ffmpeg, etc.)
    Call this at the very start of main.py
    """
    # If we are bundled (PyInstaller), add the temp dir to PATH
    # so that 'ffmpeg' command works if we bundled the executable there.
    if hasattr(sys, '_MEIPASS'):
        os.environ["PATH"] += os.pathsep + sys._MEIPASS
