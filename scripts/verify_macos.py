"""Check the packaged media dependency tree, not the build host's Homebrew files."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys

from macholib.MachO import MachO  # Installed with PyInstaller on macOS.


def verify_links(frameworks):
    pending = [frameworks / name for name in ('libmpv.dylib', 'bin/ffmpeg', 'bin/ffprobe')]
    checked = set()
    while pending:
        path = pending.pop().resolve(strict=True)
        if not path.is_relative_to(frameworks):
            raise SystemExit(f'Media dependency outside the app: {path}')
        if path in checked:
            continue
        checked.add(path)
        for header in MachO(str(path)).headers:
            for _, _, dependency in header.walkRelocatables():
                if dependency.startswith(('/usr/lib/', '/System/Library/')):
                    continue
                if dependency.startswith('@rpath/'):
                    pending.append(frameworks / dependency.removeprefix('@rpath/'))
                elif dependency.startswith('@loader_path/'):
                    pending.append(path.parent / dependency.removeprefix('@loader_path/'))
                else:
                    raise SystemExit(f'{path.name}: non-portable dependency: {dependency}')
    print(f'Checked {len(checked)} bundled media binaries')


if __name__ == '__main__':
    root = (Path(sys.argv[1]) / 'Contents/Frameworks').resolve(strict=True)
    verify_links(root)
    # A file can exist inside the bundle but still be unreachable by dyld.
    mpv = ctypes.CDLL(str(root / 'libmpv.dylib'))
    mpv.mpv_client_api_version.restype = ctypes.c_ulong
    print(f'Loaded bundled libmpv, client API {mpv.mpv_client_api_version():#x}')
    for tool in ('ffmpeg', 'ffprobe'):
        subprocess.run([root / 'bin' / tool, '-version'], check=True, timeout=20,
                       env={'PATH': '/usr/bin:/bin', 'HOME': os.environ['HOME']},
                       stdout=subprocess.DEVNULL)
