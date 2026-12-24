import json
import os
from pathlib import Path

from src.index import InvertedIndex

# Increase this when the saved format or the tokenizer changes,
# so that old index files are rebuilt instead of misread
VERSION = 1


class SavedIndex:
    """Everything we keep on disk between two runs."""

    def __init__(self, root: str):
        self.root = root  # the folder that was indexed
        self.index = InvertedIndex()
        self.stamps = {}  # { file_path: [size, modified time] }


def save(saved: SavedIndex, index_folder: Path) -> None:
    index_folder.mkdir(parents=True, exist_ok=True)
    # "*" makes git ignore everything in this folder, including this file
    (index_folder / ".gitignore").write_text("*\n")

    text = json.dumps({
        "version": VERSION,
        "root": saved.root,
        "stamps": saved.stamps,
        "registry": saved.index.registry,
    })
    # Write to a second file, then swap: a crash cannot leave a half-written index
    temporary_file = index_folder / "index.json.tmp"
    temporary_file.write_text(text)
    os.replace(temporary_file, index_folder / "index.json")


def load(index_folder: Path) -> SavedIndex:
    """Raises FileNotFoundError if there is no index, ValueError if it is unusable."""
    # json.loads raises a kind of ValueError when the text is not JSON
    data = json.loads((index_folder / "index.json").read_text())
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise ValueError("damaged index, or made by another version")

    saved = SavedIndex(data["root"])
    saved.stamps = data["stamps"]
    saved.index.registry = data["registry"]
    # words_in_file is not saved, because it can be worked out from the registry
    for word, files in saved.index.registry.items():
        for file_path in files:
            saved.index.words_in_file.setdefault(file_path, set()).add(word)
    return saved
