---
name: apply-jobs-cloud
description: "Prepare job applications from PDF/DOCX resumes, reconcile personal facts, select role-specific attachments, create a cloud browser session for the user's own login, and fill reviewed application fields. Use for cloud-assisted recruitment forms with human login and final submission."
---
# Cloud job application assistant

Use this skill for resume intake → confirmed profile → cloud login handoff → observed field mapping → reviewed filling → user submission. The Python runtime is a deterministic executor; the host AI extracts semantic facts and matches jobs.

## Workflow
1. Read references/runtime.md for setup. Run `intake FILE` on each resume. Read complete extracted text; scanned PDFs need host OCR. Reconcile versions into assets/profile.example.json format. Keep sources and ask the user about material conflicts. Never invent credentials, dates, GPA, achievements or eligibility. Keep actual files outside this skill/repository.
2. Read the actual job posting using available search/browser tools. Check responsibilities, graduation window, location and deadline. Explain fit/gaps. This runtime has no recruitment search API. Choose an explicitly configured attachment category (`data` or `product`), with user input if ambiguous.
3. Only for a user-requested live run, call `cloud-start --state PRIVATE_DIR/session.json`, then `cloud-open` with the job/platform URL. This creates a paid Browserbase session with a 15 minute limit. Give the returned live_view link privately. Missing credentials means blocked, never simulated live success.
4. Have the user log in directly in live view. Never request/store passwords or SMS codes; do not automate CAPTCHA or identity checks. Wait for completion, then `cloud-inspect` to verify the actual form. Revalidate after redirects. If blocked, hand back to the user.
5. Read references/forms.md. Build a mapping from current visible exact labels. No guessed CSS/XPath or historic Zhaopin selectors. Complex widgets, unlabeled files, password/hidden controls or identity fields require manual handoff.
6. Run `plan` with confirmed profile, observed mapping, category and actual application URL. Present the employer/job, every planned value, missing fields, attachment filename and hash. Ask for review of this concrete plan before filling, which may autosave to the employer. Unknown required fields block execution. Sensitive fields are manual-only in this version.
7. After review, run `cloud-fill --approved-sha REVIEWED_PLAN_SHA`. Never treat a calculated hash as user consent. On failure, report partial status and re-inspect before retrying. This command only fills approved text/native selects and uploads the verified attachment. It never clicks submit/save/next.
8. Inspect readback and page validation. The user submits in live view. Only after observing explicit success/receipt, use `record`. Duplicate canonical job URL + profile fingerprint is blocked. Do not record pending/failed applications as submitted.
9. `cloud-close` when done, including error exits. If release fails, tell the user to stop the session in their provider dashboard. Never claim provider-held recordings were deleted.

## Required validation
Run `python -m unittest discover -s scripts/tests -v` and `python scripts/assistant.py demo`.
Demo and local fixtures do not validate real employer compatibility. No browser credentials are bundled.
The localhost UI demonstrates upload, editable confirmed profile, simulated login and preview. Live cloud execution is through the commands above; no independent LLM is built in.
Never commit real resumes, profile files, API keys, CDP/live-view URLs, cookies or runtime state.
