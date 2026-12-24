---
name: feature-deliver
description: Implement an approved ResearchScribe feature, verify it through tests and the real interface, record the evidence and open its pull request. Use only after the researcher has explicitly approved that feature's design.
---

# Deliver an approved feature

Follow `AGENTS.md` rules 2–4. First confirm that the researcher's design approval is explicit. Record its wording and where it was given in the feature record, then change the status line to **Design approved.**

## Implement

- Deliver all applicable layers: backend in `app/`, frontend in `web/src/`, SQLite migrations, integrations, error handling and recovery, tests and usage documentation in `README.md`.
- Make small local commits with the feature ID, for example `feat(FNN): <behavior>` and `fix(FNN): <defect>`.
- Keep private research material, credentials, local databases and working data out of Git. Use a temporary `RESEARCHSCRIBE_DATA_DIR` for every run.

## Automated checks

Run all of these and record the counts and results:

```sh
npm --prefix web run build
python3 -m unittest discover -s tests/repository -v
uv run python -m unittest discover -s tests/bootstrap -v
npm --prefix web exec -- playwright test web/tests/launch.spec.ts
```

Add regression coverage to `tests/bootstrap/` and `web/tests/launch.spec.ts`. Commit it as `test(FNN): verify <behavior>`.

## Manual verification

1. Launch with fictional data. Set `RESEARCHSCRIBE_DATA_DIR` to a new temporary directory and seed it with `uv run python tests/bootstrap/seed_review_workspace.py <dir>` if a review workspace is needed. Then run `uv run researchscribe --no-browser` in the background. The launcher prints a one-time `/launch?token=` link.
2. Walk through the acceptance steps in Chrome with the claude-in-chrome tools, at desktop and phone widths. Use only the one-time link and fictional data. Record a GIF when the steps are many.
3. Save committed screenshots with Playwright. Write a short script in the session scratchpad, not the repository, and run it with `CHROME_CHANNEL=chrome NODE_PATH=web/node_modules node <script>.cjs <link> <png>`. Leave out `CHROME_CHANNEL` when Playwright's own Chromium is installed:

   ```js
   const { chromium } = require('@playwright/test')
   ;(async () => {
     const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || undefined })
     const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
     await page.goto(process.argv[2])   // one-time launch link
     await page.waitForLoadState('networkidle')
     // navigate to the screen under review, e.g. await page.goto(origin + '/#/projects/<id>/activity')
     await page.screenshot({ path: process.argv[3] })   // docs/development/features/FNN/<name>.png
     await browser.close()
   })()
   ```

4. Stop the launcher you started by its process ID.

## Record and open the PR

1. In the feature record, add a **Verification record**. It lists the automated results and what you observed in the interface, links the screenshots, and states any coverage you did not do, such as a physical phone or a screen reader.
2. Update the README usage paragraph and the roadmap status.
3. Commit `docs(FNN): link the <feature> review`.
4. Confirm `gh auth status` shows `sinsankio`. Push the branch and open one PR against `main`. Fill the four sections of `.github/pull_request_template.md`: approved design, implementation, verification and merge decision. End the PR with "Final researcher acceptance is pending."
5. Give the researcher the PR link and the repeatable walkthrough. Start the server on a fictional temporary workspace (and any extra workspace a step needs, such as an older-version one for an upgrade), give the one-time links, and give numbered test steps that follow the acceptance criteria, with the expected result for each. Ask the researcher to verify manually and to give final approval or requested changes in the conversation. Stop the servers by PID when they finish.
6. Make review fixes on the same branch with `fix(FNN)` commits, re-run the checks and update the record.

Do not merge. Merging belongs to `feature-checkpoint`, after explicit final approval.
