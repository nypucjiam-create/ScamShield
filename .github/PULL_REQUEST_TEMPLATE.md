## What changes

## Why

## How it was verified
- [ ] Backend: `uv run ruff check . && uv run pytest -q`
- [ ] Frontend: `npm run lint && npm run typecheck && npm run build`
- [ ] `npx playwright test` if user-facing flows changed
- [ ] No secrets, real credentials or raw user content added
- [ ] UI text added in KK, RU and EN
