import os
import sys
import ctypes

# This hook runs at the very beginning of the bundled executable's execution,
# before the main script and before any imports.

# macOS 26+: CFBundleGetMainBundle() returns NULL during Qt static initializers
# unless NSApplication is pre-initialized. Fix by calling [NSApplication sharedApplication]
# before any PyQt6 import triggers the Qt static initializers.
if sys.platform == 'darwin' and getattr(sys, 'frozen', False):
    try:
        objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        objc.objc_msgSend.restype = ctypes.c_void_p
        objc.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        NSApp = objc.objc_getClass(b'NSApplication')
        sel = objc.sel_registerName(b'sharedApplication')
        objc.objc_msgSend(NSApp, sel)
    except Exception:
        pass

if getattr(sys, 'frozen', False):
    # PyInstaller temp folder
    bundle_dir = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    
    # 1. Update PATH for Windows (so ctypes.util.find_library can find mpv-1.dll)
    if os.name == 'nt':
        os.environ["PATH"] = bundle_dir + os.pathsep + os.environ.get("PATH", "")
        # For Python 3.8+, we also need add_dll_directory
        if hasattr(os, 'add_dll_directory'):
            try:
                os.add_dll_directory(bundle_dir)
            except Exception:
                pass

    # 2. Update DYLD_LIBRARY_PATH for macOS
    elif sys.platform == 'darwin':
        # Add both root and Frameworks as fallback
        frameworks_dir = os.path.join(bundle_dir, 'Contents', 'Frameworks')
        lib_paths = [bundle_dir, frameworks_dir]
        existing = os.environ.get("DYLD_LIBRARY_PATH", "")
        os.environ["DYLD_LIBRARY_PATH"] = ":".join(lib_paths) + (":" + existing if existing else "")

    # 3. Update LD_LIBRARY_PATH for Linux
    else:
        existing = os.environ.get("LD_LIBRARY_PATH", "")
        os.environ["LD_LIBRARY_PATH"] = bundle_dir + (":" + existing if existing else "")
