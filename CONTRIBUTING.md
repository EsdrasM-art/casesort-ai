# Contributing

Thanks for your interest. CaseSort AI is a course prototype, but issues and pull requests are welcome.

## Set up

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m casesort.seed --reviewed
pytest
```

## Ground rules

- **Synthetic data only.** Never add real client names, documents, or matter numbers to code, tests, issues, or screenshots.
- **No secrets.** Keep API keys in `.env` (ignored by git). Never paste a key into an issue or PR.
- **Keep the boundaries.** CaseSort must not give legal advice, value a case, or contact anyone outside the firm. A change that weakens these controls will not be merged. `tests/test_controls.py` checks them.
- **Humans confirm.** New AI features may only *propose* candidates. Anything that becomes "confirmed" must go through a staff action.

## Making a change

1. Open an issue that describes the problem and which requirement (FR/NFR) it touches.
2. Create a branch, make the change, and add or update a test. Name tests after the requirement when you can (`test_fr05_...`).
3. Run `pytest` and make sure everything passes.
4. Open a pull request using the template. If an AI tool wrote part of the change, say so and add a `Co-authored-by` line to the commit.
