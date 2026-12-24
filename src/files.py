import os
from pathlib import Path
from typing import Iterator, List, Optional

SKIPPED_FOLDERS = {".git", ".venv", "node_modules", ".codesearch"}
MAX_FILE_SIZE = 1_000_000  # bytes


def find_files(folder: Path) -> Iterator[Path]:
    """Yields every file in the folder and its subfolders, in a fixed order."""
    for current_folder, subfolders, file_names in os.walk(folder):
        # Changing this list in place tells os.walk which subfolders to enter
        subfolders[:] = sorted(set(subfolders) - SKIPPED_FOLDERS)
        for name in sorted(file_names):
            yield Path(current_folder, name)


def get_stamp(path: Path) -> List[int]:
    """Returns [size, modified time]. If it stays the same, so did the file."""
    info = path.stat()
    return [info.st_size, info.st_mtime_ns]


def read_text(path: Path) -> Optional[str]:
    """Returns the file's text, or None if we do not want to index the file."""
    # is_file() is False for things like pipes, which could block us forever
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE_SIZE:
        return None
    data = path.read_bytes()
    # Text almost never contains a zero byte, but binary files usually do
    if b"\0" in data:
        return None
    # Bytes that are not valid UTF-8 become a replacement character, not an error
    return data.decode("utf-8", errors="replace")
