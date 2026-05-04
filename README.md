# YÖKAtlas Arşiv

YÖKAtlas Arşiv is a small archive browser for YKS program data. It lets you filter programs by university, city, department, type, year, and TBS, then open a program detail page with yearly TBS, taban, kontenjan, yerleşen, and distribution charts.

## Run Locally

The local app uses Python's standard library and the SQLite database in this repository.

```bash
python3 main.py
```

Then open:

```text
http://127.0.0.1:8000
```

You can also choose a host or port:

```bash
python3 main.py --host 0.0.0.0 --port 8000
```

## Static GitHub Pages Build

GitHub Pages cannot run the Python server, so this repository includes a static build script. It exports the SQLite data into `docs/index.html`, where filtering and detail pages run in the browser.

Regenerate the static site after changing the database or the static template:

```bash
python3 build_static.py
```

The generated file is:

```text
docs/index.html
```

## Publish On GitHub Pages

1. Push the repository to GitHub.
2. Go to `Settings` -> `Pages`.
3. Set `Build and deployment` to `Deploy from a branch`.
4. Select the `main` branch and `/docs` folder.
5. Save.

GitHub will publish the site at:

```text
https://<username>.github.io/<repository-name>/
```

## Data

The app reads from:

```text
yks_aprograms.db
```

The static page embeds exported data from that database. If the database changes, run `python3 build_static.py` again before publishing.
