"""Compares this tool with ripgrep on the source code of Django. Linux only.

    git clone --depth 1 --branch 6.1.4 https://github.com/django/django ../django
    python benchmark.py ../django

The results are printed and saved in benchmark_results.md.
"""
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from src import storage
from src.files import find_files, read_text
from src.query import QueryEngine
from src.tokenizer import CodeTokenizer

PROJECT = Path(__file__).resolve().parent
DJANGO_VERSION = "6.1.4"
DJANGO_COMMIT = "839abf0081a919cce3b73c11830df1a3482f2443"
RUNS = 5  # every measurement is repeated this many times
QUERIES = ["queryset", "get queryset", "def save", "HttpResponseRedirect", "flux capacitor"]


def median_time(action) -> float:
    """Runs the action RUNS times and returns the median time in seconds."""
    times = []
    for _ in range(RUNS):
        start = time.perf_counter()
        action()
        times.append(time.perf_counter() - start)
    return statistics.median(times)


def run(command) -> str:
    """Runs a command and returns what it printed."""
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
    # ripgrep uses exit code 1 to say "nothing found", which is fine
    if result.returncode > 1 or result.stderr:
        sys.exit(f"This command failed: {command}\n{result.stderr}")
    return result.stdout


def median_memory(command) -> float:
    """Returns the median peak memory of a command, in MB.

    On Linux a new process starts with the peak memory of the process that started
    it. If this big Python program started ripgrep, we would measure ourselves. So a
    small shell runs the command, then turns into Python (that is what "exec" does)
    and asks Linux for the peak memory of the command that just finished.
    """
    ask = "import resource; print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)"
    script = 'out=$1; python=$2; ask=$3; shift 3; "$@" > "$out"; exec "$python" -c "$ask"'
    peaks = []
    with tempfile.NamedTemporaryFile() as output:
        for _ in range(RUNS):
            kilobytes = run(["sh", "-c", script, "sh", output.name, sys.executable, ask, *command])
            peaks.append(int(kilobytes) / 1024)
    return statistics.median(peaks)


def copy_files(source: Path, target: Path) -> int:
    """Copies only the files our tool indexes, so both tools read the same files."""
    count = 0
    for path in find_files(source):
        if read_text(path) is not None:
            copy = target / path.relative_to(source)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, copy)
            count += 1
    return count


def ripgrep_command(words, folder: Path) -> list:
    # Our tool ignores upper and lower case, and allows signs such as "_" or "("
    # between words. This pattern asks ripgrep for the same thing.
    pattern = r"[\W_]*".join(words)
    return ["rg", "--ignore-case", "--line-number", "--column", "--no-heading",
            "--no-config", "--no-ignore", "--hidden", pattern, str(folder)]


def measure(django: Path, work_folder: Path) -> str:
    files = work_folder / "files"
    index_folder = work_folder / "index"
    file_count = copy_files(django, files)
    total_size = sum(path.stat().st_size for path in find_files(files)) / 1e6

    index_command = [sys.executable, str(PROJECT / "main.py"),
                     "index", str(files), "--index-in", str(index_folder)]

    def index_from_nothing():
        shutil.rmtree(index_folder, ignore_errors=True)
        run(index_command)

    index_time = median_time(index_from_nothing)
    update_time = median_time(lambda: run(index_command))
    index_size = (index_folder / ".codesearch" / "index.json").stat().st_size / 1e6

    # A new index is needed each time, or we would measure an update
    shutil.rmtree(index_folder)
    index_memory = median_memory(["sh", "-c", 'rm -rf "$1"; shift; "$@"', "sh",
                                  str(index_folder), *index_command])

    load_time = median_time(lambda: storage.load(index_folder / ".codesearch"))
    saved = storage.load(index_folder / ".codesearch")
    tokenizer = CodeTokenizer()
    engine = QueryEngine(saved.index, tokenizer)

    rows = []
    our_memory = []
    ripgrep_memory = []
    for query in QUERIES:
        words = [word for word, _, _, _ in tokenizer.tokenize(query)]
        our_command = [sys.executable, str(PROJECT / "main.py"),
                       "search", query, "--in", str(index_folder)]
        rg_command = ripgrep_command(words, files)

        search_time = median_time(lambda: engine.search(query))
        our_total = median_time(lambda: run(our_command))
        rg_total = median_time(lambda: run(rg_command))
        our_memory.append(median_memory(our_command))
        ripgrep_memory.append(median_memory(rg_command))

        our_lines = {(result.file_path, line) for result in engine.search(query)
                     if result.is_phrase for line, _ in result.matches}
        rg_lines = run(rg_command).count("\n")
        rows.append(f"| `{query}` | {search_time * 1000:.2f} ms | {our_total * 1000:.0f} ms "
                    f"| {rg_total * 1000:.0f} ms | {len(our_lines)} | {rg_lines} |")

    ripgrep_version = run(["rg", "--version"]).split("\n")[0]
    return "\n".join([
        f"Django {DJANGO_VERSION}, commit `{DJANGO_COMMIT[:10]}`: "
        f"{file_count} files, {total_size:.1f} MB of text.",
        f"Python {platform.python_version()}, {ripgrep_version}, {processor_name()}.",
        f"Each number is the median of {RUNS} runs.",
        "",
        "| | This tool | ripgrep |",
        "|---|---|---|",
        f"| Build the index | {index_time:.2f} s | not needed |",
        f"| Update the index when nothing changed | {update_time:.2f} s | not needed |",
        f"| Index size on disk | {index_size:.1f} MB | none |",
        f"| Load the index, on every search | {load_time:.2f} s | not needed |",
        f"| Peak memory while indexing | {index_memory:.0f} MB | not needed |",
        f"| Peak memory while searching, worst query | {max(our_memory):.0f} MB "
        f"| {max(ripgrep_memory):.0f} MB |",
        "",
        "| Query | Our search, index already loaded | Our whole command | ripgrep whole command "
        "| Lines we find | Lines ripgrep finds |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
    ])


def processor_name() -> str:
    for line in Path("/proc/cpuinfo").read_text().split("\n"):
        if line.startswith("model name"):
            return line.split(":")[1].strip()
    return "unknown processor"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python benchmark.py <django folder>")
    if shutil.which("rg") is None:
        sys.exit("Please install ripgrep first.")
    django = Path(sys.argv[1])
    commit = run(["git", "-C", str(django), "rev-parse", "HEAD"]).strip()
    changes = run(["git", "-C", str(django), "status", "--porcelain"])
    if commit != DJANGO_COMMIT or changes:
        sys.exit(f"Please use an unchanged copy of Django {DJANGO_VERSION}, commit {DJANGO_COMMIT}")

    with tempfile.TemporaryDirectory() as work_folder:
        report = measure(django, Path(work_folder))
    print(report)
    (PROJECT / "benchmark_results.md").write_text(report)


if __name__ == "__main__":
    main()
