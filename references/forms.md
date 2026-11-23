# Observed form mapping
Use exact labels from cloud-inspect, matching exactly once:
```json
{"fields":[{"label":"姓名","key":"name","kind":"text","required":true},{"label":"邮箱","key":"email","kind":"text","required":true}],"file_label":"上传简历"}
```
Only text and native select supported. Select values must equal visible option labels. Custom dropdowns, repeaters, iframes and unlabeled fields are manual handoff. Do not broaden selectors to bypass a mismatch.
Plan freezes values, actual application URL, mapping, attachment SHA256 and profile fingerprint. A readback verifies controls, not employer acceptance. User submits after review; record only actual success.
Different positions in the same company remain distinct. Deduplication removes tracking parameters only, preserving job IDs. Do not use the platform homepage as a job URL when recording.
