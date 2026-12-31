"""Local output policy. Never change permissions on an existing project."""
import os
import stat
from pathlib import Path


def protect(path, *, directory=False):
    os.umask(0o077)
    path = Path(path)
    if os.name != 'posix' or path.is_symlink():
        raise ValueError('Use a private POSIX workspace without output symlinks')
    resolved = path.resolve()
    if any(os.path.lexists(p / '.git') for p in (resolved, *resolved.parents)):
        raise ValueError('Choose a private directory outside version control')
    if directory and resolved.is_dir():
        if any(resolved.iterdir()):
            raise FileExistsError('Choose a new output directory')
        parent = resolved
    else:
        if resolved.exists():
            raise FileExistsError('Choose a new output path')
        parent = next(p for p in resolved.parents if p.exists())
    info = parent.stat()
    private = info.st_uid == os.getuid() and not info.st_mode & 0o077
    sticky = bool(info.st_mode & stat.S_ISVTX) and info.st_uid in (0, os.getuid())
    if not parent.is_dir() or not (private or (directory and parent != resolved and sticky)):
        raise ValueError('Use an owner-only workspace (0700) outside the repository')


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Create a new private run directory")
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    protect(folder, directory=True)
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
