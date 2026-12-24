# Code search

A small command line tool that searches the words inside code. It splits names
into words, so `http server` finds `HTTPServer`, `http_server` and `httpServer`.
It shows the best matching files first.

I built it to learn how search engines work. The tokenizer, the index and the
ranking are implemented from scratch with only the Python standard library, and
no search library. I built this version with Claude Code's help.

For everyday searching, use [ripgrep](https://github.com/BurntSushi/ripgrep). It
is much faster and uses far less memory. The benchmark below shows by how much.

## How to use it

You need Python 3.10 or newer. There is nothing to install.

```
python main.py index ~/project
python main.py search "http server" --in ~/project
```

Without `--in`, it searches the current folder. Run `index` again after you
change files: only new and changed files are indexed again.

| Option | What it does |
|---|---|
| `search --files 20` | show 20 files instead of 10 |
| `search --lines 50` | show up to 50 lines per file instead of 5 |
| `index --index-in FOLDER` | save the index in another folder, then use `search --in FOLDER` |

## A real example

Searching the source code of Django 6.1.4:

```
$ python main.py search "get object or 404" --in ../django --files 3 --lines 2
Exact matches (15)
tests/get_object_or_404/tests.py:3:47: from django.shortcuts import get_list_or_404, get_object_or_404
tests/get_object_or_404/tests.py:9:7: class GetObjectOr404Tests(TestCase):
tests/get_object_or_404/tests.py: 17 more, use --lines to see them
tests/async/test_async_shortcuts.py:44:20: async def test_get_object_or_404_bad_class(self):
django/shortcuts.py:70:5: get_object_or_404) or a `filter()` method (for get_list_or_404) might do
django/shortcuts.py:79:5: def get_object_or_404(klass, *args, **kwargs):
django/shortcuts.py: 2 more, use --lines to see them
Showing 3 of 81 files. Use --files to see more.
```

One search found both `get_object_or_404` and `GetObjectOr404Tests`. The numbers
after the file name are the line and the column.

## How it works

1. **Find the files** (`src/files.py`). Skip `.git`, `.venv`, `node_modules`,
   `.codesearch`, links, files over 1 MB, and files with a zero byte, which are
   almost always binary.
2. **Split the text into words** (`src/tokenizer.py`). `getUserName` becomes
   `get`, `user`, `name`. Each word gets a position: 0, 1, 2 and so on.
3. **Build an inverted index** (`src/index.py`). Like the index at the back of a
   book, it says for every word which files contain it, and where.
4. **Save it** (`src/storage.py`) as JSON in `.codesearch`, with the size and
   modified time of each file. Next time, files where both are the same are skipped.
5. **Search** (`src/query.py`). The query is split in the same way. Files must
   contain all the words. It is an exact match if the positions go up by one on
   the same line. Exact matches come first, then the other files.
6. **Rank** (`src/ranking.py`). Both groups are ordered with BM25, a well-known
   formula. A file scores higher if it repeats the query words, but each repeat
   helps less. Rare words count more than common ones, and long files are held back.

## Benchmark

`benchmark.py` gives both tools the same files. ripgrep gets a pattern that also
ignores case and allows signs such as `_` between the words. "Whole command" is
what you wait for when you type the command.

Django 6.1.4, commit `839abf0081`: 5703 files, 38.2 MB of text.
Python 3.14.10, ripgrep 16.0.0, AMD Ryzen 7 5800H with Radeon Graphics.
Each number is the median of 5 runs.

| | This tool | ripgrep |
|---|---|---|
| Build the index | 13.09 s | not needed |
| Update the index when nothing changed | 5.05 s | not needed |
| Index size on disk | 131.3 MB | none |
| Load the index, on every search | 2.86 s | not needed |
| Peak memory while indexing | 1080 MB | not needed |
| Peak memory while searching, worst query | 1009 MB | 10 MB |

| Query | Our search, index already loaded | Our whole command | ripgrep whole command | Lines we find | Lines ripgrep finds |
|---|---|---|---|---|---|
| `queryset` | 1.85 ms | 3782 ms | 18 ms | 2226 | 4652 |
| `get queryset` | 5.64 ms | 3606 ms | 16 ms | 358 | 360 |
| `def save` | 13.77 ms | 3811 ms | 17 ms | 80 | 96 |
| `HttpResponseRedirect` | 2.44 ms | 3600 ms | 16 ms | 152 | 152 |
| `flux capacitor` | 0.01 ms | 3790 ms | 17 ms | 0 | 0 |

What this shows:

- **ripgrep wins on everything you notice when you use it**: the time of the whole
  command for every query, memory, disk space, and needing no index at all.
- **Our search step is quick once the index is loaded**, because it looks words up
  instead of reading every file. But every command has to load the whole index
  first, and that takes far longer than ripgrep needs for the entire job. The two
  columns do not measure the same work, so this is not a win over ripgrep.
- **The tools do not find exactly the same lines.** ripgrep matches parts of words,
  so `queryset` also finds `querysets` and `QuerySet`. Our tool finds neither, for
  the reasons under Limits.
- ripgrep prints every match. Our command prints the 10 best files.

What this tool adds is the order of the results, and splitting names into words
without having to write a pattern.

To run it yourself (Linux, with git and ripgrep installed):

```
git clone --depth 1 --branch 6.1.4 https://github.com/django/django ../django
python benchmark.py ../django
```

## Limits

- The whole index is loaded into memory for every search, which is slow and uses
  a lot of memory on big projects.
- Only whole words match: `connect` does not find `connection`.
- Names are split at capital letters, so the query needs the same splits.
  `httpserver` does not find `HTTPServer`, and `queryset` does not find `QuerySet`.
- Plurals of short forms split badly: `URLs` becomes `ur` and `ls`.
- Signs are ignored: `a + b` and `a.b` are the same search. This also means a
  `\n` inside a string sticks to the next word: `"\nhello"` is read as `nhello`.
- An exact match must be on one line.
- `.gitignore` is not read, so generated text files may be indexed.
- A changed file is missed if its size and modified time are both the same as before.
- The benchmark covers one project on one laptop, with other programs running, so
  small differences between the numbers mean little.

## Tests

```
python -m pip install pytest
python -m pytest
```

GitHub Actions runs them on every push.
