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
