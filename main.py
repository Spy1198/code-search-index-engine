import argparse
import os
import shlex
import sys
import time
from pathlib import Path

from src import storage
from src.files import find_files, get_stamp, read_text
from src.query import QueryEngine, Result
from src.tokenizer import CodeTokenizer


def command_line(*arguments) -> str:
    """Returns a command the user can copy, with quotes where they are needed."""
    return "python " + shlex.join([sys.argv[0], *arguments])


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


def search_command(query: str, folder: Path, max_files: int, max_lines: int) -> None:
    """Prints the best files for the query, with their matching lines."""
    if not folder.is_dir():
        sys.exit(f"Not a folder: {folder}")
    folder = folder.resolve()
    try:
        saved = storage.load(folder / ".codesearch")
    except FileNotFoundError:
        sys.exit(
            f"No index found in {folder}\n"
            f"If you indexed another folder, say which one:\n"
            f"  {command_line('search', query)} --in <folder>\n"
            f"To index this folder:\n"
            f"  {command_line('index', str(folder))}"
        )
    except ValueError:
        sys.exit(
            f"The index in {folder} cannot be read. To build it again:\n"
            f"  {command_line('index', str(folder))}"
        )

    tokenizer = CodeTokenizer()
    if not list(tokenizer.tokenize(query)):
        sys.exit("The query has no words to search for.")

    results = QueryEngine(saved.index, tokenizer).search(query)
    if not results:
        print(f"No files contain all of these words: {query}")
        return

    phrase_count = sum(result.is_phrase for result in results)
    previous_is_phrase = None
    for result in results[:max_files]:
        if result.is_phrase != previous_is_phrase:  # a new group starts here
            if result.is_phrase:
                print(f"Exact matches ({phrase_count})")
            else:
                print(f"All the words, but not together ({len(results) - phrase_count})")
            previous_is_phrase = result.is_phrase
        print_result(result, saved, max_lines)
    if len(results) > max_files:
        print(f"Showing {max_files} of {len(results)} files. Use --files to see more.")


def print_result(result: Result, saved: storage.SavedIndex, max_lines: int) -> None:
    """Prints one file's matches as file:line:column: text."""
    name = result.file_path
    path = Path(saved.root, name)
    # The saved line numbers are only right if the file is still the same
    try:
        text = read_text(path) if get_stamp(path) == saved.stamps[name] else None
    except OSError:
        text = None
    if text is None:
        print(f"{name}: changed since it was indexed, please index again")
        return

    lines = text.split("\n")
    for line, column in result.matches[:max_lines]:
        print(f"{name}:{line}:{column}: {lines[line - 1].strip()}")
    if len(result.matches) > max_lines:
        print(f"{name}: {len(result.matches) - max_lines} more, use --lines to see them")


def positive_number(text: str) -> int:
    """Lets argparse reject numbers such as 0 and -1 with a clear message."""
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def main(arguments=None) -> None:
    parser = argparse.ArgumentParser(description="A small code search tool.")
    commands = parser.add_subparsers(dest="command", required=True)

    index_parser = commands.add_parser("index", help="index a folder, or update its index")
    index_parser.add_argument("folder", type=Path)
    index_parser.add_argument(
        "--index-in", type=Path, metavar="FOLDER",
        help="save the index in this other folder, then search with --in that folder",
    )

    search_parser = commands.add_parser("search", help="find the files that best match some words")
    search_parser.add_argument("query", nargs="+")
    search_parser.add_argument(
        "--in", dest="folder", type=Path, metavar="FOLDER", default=Path("."),
        help="the folder you indexed (default: the current folder)",
    )
    search_parser.add_argument(
        "--files", type=positive_number, default=10,
        help="how many files to show (default: 10)",
    )
    search_parser.add_argument(
        "--lines", type=positive_number, default=5,
        help="how many lines to show for each file (default: 5)",
    )

    options = parser.parse_args(arguments)
    if options.command == "index":
        index_command(options.folder, (options.index_in or options.folder) / ".codesearch")
    else:
        search_command(" ".join(options.query), options.folder, options.files, options.lines)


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
