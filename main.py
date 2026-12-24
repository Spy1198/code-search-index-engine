import argparse
import os
import sys
import time
from pathlib import Path

from src import storage
from src.files import find_files, get_stamp, read_text
from src.query import QueryEngine
from src.tokenizer import CodeTokenizer

HOW_TO_INDEX = "Run this first: python main.py index <folder>"


def index_command(folder: Path, index_folder: Path) -> None:
    """Brings the saved index up to date with the files in the folder."""
    if not folder.is_dir():
        sys.exit(f"Not a folder: {folder}")
    start = time.perf_counter()
    root = str(folder.resolve())

    try:
        saved = storage.load(index_folder)
    except (FileNotFoundError, ValueError):
        saved = storage.SavedIndex(root)
    if saved.root != root:  # this index belongs to another folder
        saved = storage.SavedIndex(root)

    tokenizer = CodeTokenizer()
    files_to_keep = set()
    indexed = unchanged = skipped = 0

    for path in find_files(folder):
        name = path.relative_to(folder).as_posix()
        try:
            stamp = get_stamp(path)
            if saved.stamps.get(name) == stamp:
                files_to_keep.add(name)
                unchanged += 1
                continue
            text = read_text(path)
        except OSError:  # for example a broken link, or no permission to read
            text = None
        if text is None:
            skipped += 1
            continue
        saved.index.add_file(name, tokenizer.tokenize(text))
        saved.stamps[name] = stamp
        files_to_keep.add(name)
        indexed += 1

    # Forget files that were indexed before but are now deleted or skipped
    files_to_remove = set(saved.stamps) - files_to_keep
    for name in files_to_remove:
        saved.index.remove_file(name)
        del saved.stamps[name]

    storage.save(saved, index_folder)
    seconds = time.perf_counter() - start
    print(
        f"{indexed} indexed, {unchanged} unchanged, "
        f"{len(files_to_remove)} removed, {skipped} skipped in {seconds:.2f} s"
    )


def search_command(query: str, index_folder: Path) -> None:
    """Prints every match as file:line:column: text."""
    try:
        saved = storage.load(index_folder)
    except FileNotFoundError:
        sys.exit(f"No index found in {index_folder}. {HOW_TO_INDEX}")
    except ValueError:
        sys.exit(f"The index in {index_folder} cannot be read. {HOW_TO_INDEX}")

    tokenizer = CodeTokenizer()
    if not list(tokenizer.tokenize(query)):
        sys.exit("The query has no words to search for.")

    results = QueryEngine(saved.index, tokenizer).phrase_search(query)
    if not results:
        print(f"No matches for: {query}")

    for name, matches in results.items():
        path = Path(saved.root, name)
        # The saved line numbers are only right if the file is still the same
        try:
            text = read_text(path) if get_stamp(path) == saved.stamps[name] else None
        except OSError:
            text = None
        if text is None:
            print(f"{name}: changed since it was indexed, please index again")
            continue
        lines = text.split("\n")
        for line, column in matches:
            print(f"{name}:{line}:{column}: {lines[line - 1].strip()}")


def main(arguments=None) -> None:
    parser = argparse.ArgumentParser(description="A small code search tool.")
    commands = parser.add_subparsers(dest="command", required=True)

    index_parser = commands.add_parser("index", help="index a folder, or update its index")
    index_parser.add_argument("folder", type=Path)
    index_parser.add_argument(
        "--index-in", type=Path, metavar="FOLDER",
        help="save the index in this folder instead of the indexed one",
    )

    search_parser = commands.add_parser("search", help="find words that appear next to each other")
    search_parser.add_argument("query", nargs="+")
    search_parser.add_argument(
        "--index-in", type=Path, metavar="FOLDER", default=Path("."),
        help="folder that holds the index (default: the current folder)",
    )

    options = parser.parse_args(arguments)
    if options.command == "index":
        index_command(options.folder, (options.index_in or options.folder) / ".codesearch")
    else:
        search_command(" ".join(options.query), options.index_in / ".codesearch")


if __name__ == "__main__":
    # If the terminal cannot show a character, print "?" instead of crashing
    sys.stdout.reconfigure(errors="replace")
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader stopped early, as in "search ... | head". That is not an error
        # for us. Python prints any leftover text on exit, so send it to nowhere.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
