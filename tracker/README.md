# Commit tracker

Draws the moving commit picture on my profile. It needs only Python.

```
python3 tracker/tracker.py out
```

`.github/workflows/commits.yml` runs it on a schedule and puts the result on the `output` branch.

It counts my commits on the default branch of my public repositories, without forks, plus commits merged into other people's projects.

`glyphs.json` holds letter outlines from [Archivo](https://github.com/Omnibus-Type/Archivo), under the [SIL Open Font License 1.1](https://openfontlicense.org).
