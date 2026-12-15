# Changelog

## Unreleased

- Power plants now come from EIA-860M (October 2026) instead of the 2019 WRI list: 14,500 plants, up from 9,500, with about 174 GW of solar and 56 GW of batteries that the old list mostly missed
- Planned plants show as rings on the map, with their expected online month. The site report adds how much is planned nearby and how much of it is under construction
- Both site models retrained on the new plant list

## 1.0.0 (December 2026)

The first full version of Pop Rocks.

### Finding sites
- A map of the US grid for the lower 48: transmission lines by voltage, estimated substations, power plants, highways and built up areas
- Five building types (Kitchen, Warehouse, Fleet depot, Factory and Heavy plant), each with the grid it needs
- **Find the best spots in view** tests about 100 points in the current view and pins the top five
- Address search through the US Census Bureau Geocoder, plus city and county search
- Ten preset markets where Atoms has offices or announced work

### Judging a site
- A site report with what the grid can support, the scores, a written description of the land and a chat box under it
- A power readiness score and two XGBoost site models, trained on real data center sites and Amazon fulfillment centers
- Site memos and chat from a local AI model through Ollama, with a built-in writer when no model is installed
- A shortlist that ranks sites side by side, with CSV export

### Setup
- A first run setup that checks for Ollama and downloads Llama 3.2 3B once
- A Mac app for Apple Silicon and Intel with a local (ad-hoc) signature, as a drag-to-Applications .dmg or a .zip
- A plain, simple layout with no numbered steps or instruction bubbles
