# Commit tracker

Draws the moving activity picture on my profile. It needs only Python and a GitHub token, which GitHub Actions provides.

```
GITHUB_TOKEN=... python3 tracker/tracker.py out
```

`.github/workflows/commits.yml` runs it on a schedule and puts the result on the `output` branch.

The total and the blocks are GitHub's daily contribution counts, with private repositories included as plain numbers. The list shows public commits only.

`glyphs.json` holds letter outlines from [Archivo](https://github.com/Omnibus-Type/Archivo), under the [SIL Open Font License 1.1](https://openfontlicense.org).
