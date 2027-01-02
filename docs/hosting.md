# Hosting the what-if app

**State today: not hosted.** The app runs locally (see the README). These are the steps I would follow, written from Streamlit's documentation as read in December 2026. I have not run them, and button names may differ.

## Putting it on Streamlit Community Cloud

1. Push `main` to GitHub.
2. Sign in at share.streamlit.io with the GitHub account that owns the repository.
3. Create an app: this repository, branch `main`, main file `app/streamlit_app.py`, Python 3.12.
4. Open the app and check that 3,100 kWh, with nothing moved, shows the middle home paying 6 pounds less.

The app installs `app/requirements.txt` (Streamlit and pandas), not the whole project, and needs no secret, account or database.

## Going back and taking it down

- To go back, revert the commit on `main` and push; the host redeploys from the branch.
- To take it down, delete the app in the Streamlit dashboard.

## Limits of the free tier

Read in December 2026: apps sleep after 12 hours without a visitor and wake when someone opens them, and memory is limited (690 MB to 2.7 GB, up to 2 processor cores, figures dated February 2024). No card is asked for.

## Readiness

The project runs locally. It does not reach a "demo" level that needs a free host, and it claims no production level.

| Area | State |
|---|---|
| Build, lint, types and tests in CI | Set up; passed on GitHub on 2026-12-26 |
| Known security holes in packages (pip-audit), update pull requests (Dependabot), code scan (CodeQL) | Set up; pip-audit and the code scan passed on GitHub on 2026-12-26, with no open alerts; Dependabot has opened update pull requests |
| One known hole left open: pillow 13.0.0, CVE-2026-137940, a crash in its image arithmetic (`ImageMath`). No fixed release on 2026-12-24. The code here does not call `ImageMath` | Not fixed; remove the exception in the CI file once a fix is out |
| Licence check | Done |
| Container runs as a normal user, with fixed image digests and a lock file | Done |
| Health check | Streamlit's own, at `/_stcore/health` |
| Input limits | The yearly figure is limited to 100 to 30,000 kWh |
| Login, rate limits, database, backups, secrets | Not needed: nothing is written or stored |
| Logs, error tracking, uptime check, load test, versioned images, test after deploy | Not done: there is no host |
