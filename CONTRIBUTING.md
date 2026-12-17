# Contributing

## Development setup

Use Python 3.11 or 3.12:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m ruff check app.py convertible_model.py scripts tests
python -m pytest
```

The unit tests are offline. Do not add tests that require live SEC, Yahoo Finance, or
Hugging Face requests.

## Branch and pull request workflow

- `main` is the production branch deployed by Streamlit Community Cloud.
- `develop` is the integration branch.
- Create a short-lived branch from `develop`, for example `feature/add-profile` or
  `fix/quote-fallback`.
- Open a pull request from that branch into `develop`, and wait for CI before merging.
- Promote tested work by opening a pull request from `develop` into `main`. The CI policy
  check rejects pull requests to `main` from any other source branch.
- Use a **merge commit** when promoting `develop` to `main`, so later promotions retain
  their shared history. Streamlit deploys after changes reach `main`.

The weekly SEC candidate workflow checks out `develop` and commits refreshed review leads
there. Candidate updates reach the deployed app when `develop` is promoted to `main`.
Keep the scheduled workflow's `contents: write` permission; do not grant it other
repository permissions.

## Protecting `main` on GitHub

Repository settings are not stored or enforced by the files in this repository. An owner
must configure them once on GitHub:

1. Open **Settings → Rules → Rulesets → New branch ruleset**.
2. Name it **Protect main**, set enforcement to **Active**, and target the branch
   `main` (pattern `refs/heads/main`).
3. Require a pull request before merging. For a solo-maintainer repository, zero required
   approvals avoids blocking your own PRs; increase this to one or more when another
   reviewer is available.
4. Require these status checks:
   - `tests (Python 3.11)`
   - `tests (Python 3.12)`
   - `PR source policy`
5. Keep branch deletion and force pushes disallowed. Do not add a bypass actor if you want
   the rules to apply to administrators as well.
6. Allow merge commits. Do not require linear history if using the recommended
   `develop`-to-`main` merge-commit promotion.

The `PR source policy` check enforces that pull requests targeting `main` originate from
`develop`; the ruleset makes the CI checks mandatory and prevents direct updates/deletion.
The `develop` branch must remain writable by the scheduled candidate workflow.

## Secrets

- Store `SEC_CONTACT_EMAIL` as a GitHub Actions repository secret for the scheduled SEC scan.
- Store `HF_TOKEN` in Streamlit Community Cloud app secrets if using the AI extractor.
- Never commit `.streamlit/secrets.toml`, API tokens, or other credentials.
