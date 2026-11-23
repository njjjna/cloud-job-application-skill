# Reproducible setup
Python 3.11+. From this skill directory:
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/assistant.py demo
.venv/bin/python -m unittest discover -s scripts/tests -v
.venv/bin/python scripts/assistant.py serve
```
On Windows use .venv\\Scripts\\python. Open the printed private localhost URL.
The UI is explicitly DEMO: PDF/DOCX upload, text extraction, editable profile, simulated login and preview. No recruitment connection, no third-party AI request. Host AI reconciles resume text; UI does not automatically infer structured facts. Refresh loses UI data. Do not expose this server publicly.

Browser fixture test (requires a machine that permits Chromium):
```bash
python -m playwright install chromium
RUN_BROWSER_TESTS=1 python -m unittest discover -s scripts/tests -v
```

## Live cloud workflow
Set BROWSERBASE_API_KEY and BROWSERBASE_PROJECT_ID in the execution environment, never in project files. Users supply their own provider account; creation may incur fees. Network access to api.browserbase.com, CDP endpoint and recruitment sites is required.
```bash
python scripts/assistant.py cloud-start --state /private/runtime/session.json
python scripts/assistant.py cloud-open --state /private/runtime/session.json --url https://www.zhaopin.com/
# user logs in using returned live_view
python scripts/assistant.py cloud-inspect --state /private/runtime/session.json
python scripts/assistant.py intake /private/resume.pdf
# host AI prepares profile and observed mapping; user verifies
python scripts/assistant.py plan --profile /private/profile.json --mapping /private/mapping.json --category data --url 'https://www.zhaopin.com/jobdetail/EXAMPLE.htm' --out /private/plan.json
# review plan, replace REVIEWED_HASH with actual approved SHA
python scripts/assistant.py cloud-fill --state /private/runtime/session.json --plan /private/plan.json --approved-sha REVIEWED_HASH
# user submits; inspect explicit success, then record
python scripts/assistant.py record --ledger /private/ledger.json --plan /private/plan.json --receipt 'actual observed receipt'
python scripts/assistant.py cloud-close --state /private/runtime/session.json
```
Only HTTPS zhaopin.com, zhipin.com, iguopin.com and subdomains allowed. Employer redirects outside allowlist require review and code extension. Password, OTP, national-ID, bank/health/marital/address fields are deliberately manual-only. Do not bypass CAPTCHA.
No persistent browser context is requested. Provider retention/recording is controlled by account settings. State uses 0600 permissions (POSIX); store under a private folder, remove via cloud-close.
Commands use official Browserbase REST sessions/create, debug/live URLs, connectUrl through Playwright CDP, and REQUEST_RELEASE. No paid sessions are created by demo/tests. Real cloud/employer flow remains unverified without user credentials.
References checked during implementation:
- https://github.com/browserbase/sdk-node/blob/main/src/resources/sessions/sessions.ts
- https://github.com/browserbase/quickstart-playwright-js/blob/main/index.ts
- https://playwright.dev/python/docs/api/class-browsertype#browser-type-connect-over-cdp

## Share/install
The entire directory is the skill, including scripts/assets/references. Copy it into a host supporting Agent Skills and Python execution. Credentials are per-user. This is not a deployed multi-user SaaS.
Use a separate GitHub repository (suggested cloud-job-application-skill), initially private. Publish source and fictional fixtures only, never runtime/cookies/real resumes. Production needs authentication, user isolation, encryption, retention controls and resource limits beyond this local prototype.
