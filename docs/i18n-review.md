# Translation review

All UI text exists in Kazakh, Russian and English (`frontend/src/messages/{kk,ru,en}.ts`), and the indicator catalog carries titles/explanations in all three (`backend/app/risk/indicators.py`).

**Status:** Russian and English were written and checked by the developer. **Kazakh text has not been reviewed by a native speaker** and must be before any public release.

Review checklist (TO BE COMPLETED WITH REAL PARTICIPANTS):
- [ ] Reviewer name / date
- [ ] UI dictionary `kk.ts`
- [ ] Indicator titles and explanations (kk)
- [ ] Knowledge-base articles (kk) in `backend/app/data/`
- [ ] Synthetic Kazakh training templates in `datasets/synthetic/generate.py`
- [ ] Message rule packs (kk keywords)

Rules for new text: every key is added to all three dictionaries in the same change (TypeScript enforces matching shapes), sentence case, no promises of guaranteed safety.
