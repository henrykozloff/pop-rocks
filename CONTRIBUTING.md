# Contributing to Pop Rocks

Thanks for helping. Pop Rocks is a small project, so the best changes are focused ones: a fix, a better data source, a clearer screen.

## Run it locally

You need Node 20 or newer. Python 3 is only needed if you want to retrain the site models.

```bash
npm install
npm run dev        # http://localhost:3000
npm run desktop    # the Electron window, with address search and the local AI wired up
```

For the local AI, install [Ollama](https://ollama.com/download) and run `ollama pull llama3.2:3b`, or use the setup screen in the app.

Before you open a pull request, check that these pass:

```bash
npx tsc --noEmit
npm test
npm run build
```

The same checks run on every pull request through `.github/workflows/test.yml`.

## Where things live

- `lib/fit.ts` holds the building types and the rules for what the grid can support. Start here to add a building type or tune a rule.
- `lib/score.ts` holds the power readiness score and the distance helpers.
- `lib/answer.ts` holds the quick check's answer rules, the facts under it and the best spots nearby. `lib/summary.ts` writes the full map's site summary.
- `components/check/quick-check.tsx` is the first screen. `components/atlas/` holds the full map, and `site-atlas.tsx` ties it together.
- `python/` trains the XGBoost models and writes them to `public/data/`.
- `tests/` checks the scoring rules and best spots against a small made up grid built in `tests/fixtures.ts`. If you change a rule or a weight, update the test that covers it.

## Good changes

- **Better public data.** A newer or more complete source for substations, plants or real industrial sites helps everyone. Include the source, its license and the date of the data in `lib/constants.ts` and the README.
- **Clearer screens.** Pop Rocks uses plain words and no icons. Keep labels to one or two words where you can, and explain a number the first time it shows up.
- **Honest numbers.** Every score says what it is built from. If you change a rule or a weight, say why in the pull request.

## Ground rules

- Keep the app working offline. Only address search and the one time model download go online.
- Don't add analytics, tracking or accounts.
- Keep AI prompts grounded in the site's facts. The model should say when the data doesn't cover something.

## Reporting a problem

Open an issue with what you clicked, what you expected and what happened. A screenshot and the site's coordinates (shown under the site name) make it much easier to reproduce.
