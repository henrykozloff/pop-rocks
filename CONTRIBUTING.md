# Contributing to Pop Rocks

Pop Rocks is a small personal project, so the best changes are focused ones: a fix, or a better source of public data.

## Run it locally

You need Python 3.11 or newer and Node 22.12 or newer.

```bash
pip install -r requirements-dev.txt
npm install && npm run build
python -m poprocks --open      # http://127.0.0.1:47615
npm run dev                    # in a second terminal, to change the web app live
```

Before you push, check that these pass. The same checks run on GitHub, where the Mac app is packaged and opened too.

```bash
python -m pytest
npm run build
```

## Good to know before you change something

- `poprocks/power.py` is the only place that decides Likely yes, Possibly or Unlikely. The list, the ranking and the report all ask it, so they can't disagree.
- `poprocks/report.py` writes every line of the side panel. Each one names its source, or is marked as an estimate.
- The blueprint draws what `poprocks/layout.py` plans, in meters. Change the plan there, not in the drawing.
- If you change a rule or a weight, update the test that covers it and say why in the commit.

## Ground rules

- Keep the app working offline, with no accounts or tracking.
- Say plainly when the data doesn't cover something. Never fill the gap with a guess.
- A new source goes in `data/MANIFEST.md` with its address, date and license, and in `poprocks/sources.py` so the app can name it.
- Plain words in the app, and no icons.

## Reporting a problem

Open an issue with what you clicked, what you expected and what happened. The coordinates of the site make it much easier to reproduce.
