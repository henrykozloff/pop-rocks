# Contributing to Pop Rocks

Thanks for helping. Pop Rocks is a small project, so the best changes are focused ones: a fix, a better data source, a clearer screen.

## Run it locally

You need Node 22.12 or newer. Python 3 is only needed if you want to retrain the site models.

```bash
npm install
npm run dev        # http://localhost:3000
npm run desktop    # the Mac app's window, with street address search
```

Before you open a pull request, check that these pass:

```bash
npx tsc --noEmit
npm test
npm run build
```

The same checks run on every pull request through `.github/workflows/test.yml`.

## Where things live

- `lib/uses.ts` holds what people can power and how each one turns into MW. Start here to add a use.
- `lib/answer.ts` decides Likely yes, Possibly or Unlikely, everywhere in the app. Start here to tune a rule.
- `lib/score.ts` builds the site report and the grid score. `lib/summary.ts` writes it out in words.
- `components/panel/` is the panel, one file per part. `components/map/layers.ts` lists every map layer.
- `python/` trains the site models and writes them to `public/data/`.
- `tests/` checks the scoring rules and best spots against a small made up grid built in `tests/fixtures.ts`. If you change a rule or a weight, update the test that covers it.

## Good changes

- **Better public data.** A newer or more complete source for substations, plants or real industrial sites helps everyone. Include the source, its license and the date of the data in `lib/constants.ts` and the README.
- **Clearer screens.** Pop Rocks uses plain words and no icons. Keep labels to one or two words where you can, and explain a number the first time it shows up.
- **Honest numbers.** Every score says what it is built from. If you change a rule or a weight, say why in the pull request.

## Ground rules

- Keep the app working offline. Only a street address search goes online.
- Don't add analytics, tracking or accounts.
- Say plainly when the data doesn't cover something, and never fill the gap with a guess.

## Reporting a problem

Open an issue with what you clicked, what you expected and what happened. A screenshot and the site's coordinates (shown under the site name) make it much easier to reproduce.
