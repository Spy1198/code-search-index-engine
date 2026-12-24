Django 6.1.4, commit `839abf0081`: 5703 files, 38.2 MB of text.
Python 3.14.10, ripgrep 16.0.0, AMD Ryzen 7 5800H with Radeon Graphics.
Each number is the median of 5 runs.

| | This tool | ripgrep |
|---|---|---|
| Build the index | 13.87 s | not needed |
| Update the index when nothing changed | 5.63 s | not needed |
| Index size on disk | 131.3 MB | none |
| Load the index, on every search | 2.93 s | not needed |
| Peak memory while indexing | 1080 MB | not needed |
| Peak memory while searching, worst query | 1009 MB | 10 MB |

| Query | Our search, index already loaded | Our whole command | ripgrep whole command | Lines we find | Lines ripgrep finds |
|---|---|---|---|---|---|
| `queryset` | 1.98 ms | 3969 ms | 16 ms | 2226 | 4652 |
| `get queryset` | 5.95 ms | 4236 ms | 19 ms | 358 | 360 |
| `def save` | 8.93 ms | 4060 ms | 16 ms | 80 | 96 |
| `HttpResponseRedirect` | 2.67 ms | 4258 ms | 23 ms | 152 | 152 |
| `flux capacitor` | 0.01 ms | 4179 ms | 18 ms | 0 | 0 |
