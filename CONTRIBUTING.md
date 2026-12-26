# Contributing to NM-SIBI

Thank you for helping improve open public-health analytics for New Mexico!

## Getting Started

1. Fork the repository and clone it locally.
2. Install frontend dependencies:
   ```bash
   npm install
   ```
3. (Optional) Create a Python virtual environment for relay or harvester work:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Start the local dev server:
   ```bash
   npm run dev
   ```

## Running Tests

Before opening a pull request, please make sure the test suite passes:

```bash
# Frontend unit & component tests
npm test -- --run

# Production build check
npm run build

# Python harvester & relay tests
pytest -q

# Optional: Playwright end-to-end tests (requires Chromium)
npm run test:e2e
```

## Guidelines

- **Keep all tests 100% offline.** Never hit `ibis.doh.nm.gov` or external federal APIs inside Vitest, Pytest, or Playwright tests—use mocked HTML/JSON fixtures.
- **Respect NMDOH infrastructure.** If you change harvester or relay code, preserve rate-limiting delays, `mod_qos` backoff, circuit breakers, and strict schema allowlists.
- **Maintain epidemiological accuracy & provenance.** Changes to `src/stats/biostats.js` must include unit tests verified against standard reference values (e.g., R / SciPy), and UI views must keep official NM-IBIS verification links intact.
- **Do not commit runtime artifacts or secrets.** Keep local SQLite databases, Parquet caches, `.env` files, and personal credentials out of Git.
- **Keep PRs focused.** Separate code changes from large regenerated `public/data/` shard updates when possible.

## Reporting Issues

Please open a GitHub issue with steps to reproduce, the indicator or query involved, and (for data or statistical discrepancies) a link to the official NM-IBIS page for comparison.
