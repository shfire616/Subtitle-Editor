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
    app_root = os.path.abspath(".")
    if hasattr(sys, '_MEIPASS'):
        app_root = getattr(sys, '_MEIPASS')
        os.environ["PATH"] = app_root + os.pathsep + os.environ.get("PATH", "")

    import platform
    current_os = platform.system()
    
    if current_os == "Darwin":
        lib_paths = [
            app_root,
            os.path.join(app_root, "Frameworks"),
            "/opt/homebrew/lib",
            "/usr/local/lib"
        ]
        existing_dyld = os.environ.get("DYLD_LIBRARY_PATH", "")
        os.environ["DYLD_LIBRARY_PATH"] = ":".join(lib_paths) + (":" + existing_dyld if existing_dyld else "")
    
    elif current_os == "Windows":
        os.environ["PATH"] = app_root + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, 'add_dll_directory'):
            try:
                os.add_dll_directory(app_root)
            except Exception:
                pass

    elif current_os == "Linux":
        existing = os.environ.get("LD_LIBRARY_PATH", "")
        os.environ["LD_LIBRARY_PATH"] = app_root + (":" + existing if existing else "")
