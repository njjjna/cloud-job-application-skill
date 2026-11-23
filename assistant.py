#!/usr/bin/env python3
"""Cloud job forms: deterministic runtime; semantic reasoning belongs to the host agent."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from xml.etree import ElementTree

DOMAINS = ("zhaopin.com", "zhipin.com", "iguopin.com")
SENSITIVE = re.compile(r"password|passwd|otp|national.?id|identity|身份证|验证码|密码|健康|婚姻|住址|银行卡|health|marital|address", re.I)

def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

def load(path):
    return json.loads(Path(path).read_text())

def private_write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(dump(value))
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def valid_url(url):
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").lower()
    if p.scheme != "https" or p.username or p.password or p.port not in (None, 443):
        raise ValueError("Only standard HTTPS recruitment URLs allowed")
    if not any(host == d or host.endswith("." + d) for d in DOMAINS):
        raise ValueError("Unreviewed destination domain")
    return url

def canonical(url):
    valid_url(url)
    p = urllib.parse.urlsplit(url)
    query = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in ("refcode", "srccode")]
    return urllib.parse.urlunsplit((p.scheme, p.netloc.lower(), p.path, urllib.parse.urlencode(sorted(query)), ""))

def extract(name, content):
    if len(content) > 10 * 1024 * 1024:
        raise ValueError("File exceeds 10 MB")
    if name.lower().endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        result = "\n".join(f"[page {i+1}]\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages))
        if not any((p.extract_text() or "").strip() for p in reader.pages):
            raise ValueError("No readable text: use host OCR")
    elif name.lower().endswith(".docx"):
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 20 * 1024 * 1024:
                raise ValueError("Expanded document too large")
            root = ElementTree.fromstring(z.read(info))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            result = "\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns)) for p in root.findall(".//w:p", ns))
    else:
        raise ValueError("Only PDF and DOCX are supported")
    if not result.strip():
        raise ValueError("Empty document")
    return {"filename": Path(name).name, "sha256": hashlib.sha256(content).hexdigest(), "text": result}

def make_plan(profile, mapping, category, url, base):
    if profile.get("confirmed") is not True:
        raise ValueError("Profile must be verified by the user")
    valid_url(url)
    if category not in ("data", "product"):
        raise ValueError("Explicit attachment category required")
    fields, labels = [], set()
    for field in mapping.get("fields", []):
        label, key, kind = field["label"], field["key"], field.get("kind", "text")
        if not isinstance(label, str) or not label or label in labels:
            raise ValueError("Labels must be nonempty and unique")
        if SENSITIVE.search(label + " " + key) or kind not in ("text", "select"):
            raise ValueError("Sensitive or unsupported control: manual handoff")
        labels.add(label)
        value = profile.get("facts", {}).get(key)
        if value is None or value == "":
            if field.get("required"):
                raise ValueError(f"Missing required fact: {key}")
            continue
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise ValueError("Fact must be scalar text or number")
        if not profile.get("sources", {}).get(key):
            raise ValueError(f"Missing source for fact: {key}")
        fields.append({"label": label, "value": str(value), "kind": kind})
    file_label = mapping.get("file_label")
    if not isinstance(file_label, str) or not file_label or file_label in labels or SENSITIVE.search(file_label):
        raise ValueError("Unique observed file label required")
    attachment = (Path(base) / profile["attachments"][category]).resolve()
    if attachment.suffix.lower() not in (".pdf", ".docx"):
        raise ValueError("Unsupported resume attachment")
    raw = attachment.read_bytes()
    if not raw or len(raw) > 10 * 1024 * 1024:
        raise ValueError("Empty or oversized attachment")
    return {"version": 1, "url": url, "created_at": int(time.time()),
            "profile_fingerprint": digest(profile["facts"]), "category": category,
            "fields": fields, "file_label": file_label,
            "attachment": str(attachment), "attachment_sha256": hashlib.sha256(raw).hexdigest()}

class Cloud:
    def __init__(self):
        self.key = os.environ.get("BROWSERBASE_API_KEY")
        self.project = os.environ.get("BROWSERBASE_PROJECT_ID")
        if not self.key or not self.project:
            raise ValueError("Configure BROWSERBASE_API_KEY and BROWSERBASE_PROJECT_ID privately")

    def request(self, method, route, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request("https://api.browserbase.com/v1" + route, data=body, method=method,
                                     headers={"X-BB-API-Key": self.key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)

    def release(self, sid):
        return self.request("POST", f"/sessions/{sid}", {"projectId": self.project, "status": "REQUEST_RELEASE"})

    def start(self, path):
        if Path(path).exists():
            raise ValueError("State already exists; close it before creating another paid session")
        session = self.request("POST", "/sessions", {"projectId": self.project, "keepAlive": True,
                   "timeout": 900, "browserSettings": {"solveCaptchas": False}})
        try:
            debug = self.request("GET", f"/sessions/{session['id']}/debug")
            live = debug.get("debuggerFullscreenUrl") or debug["debuggerUrl"]
            private_write(path, {"id": session["id"], "connect_url": session["connectUrl"],
                                 "live_view": live, "created_at": int(time.time())})
        except Exception:
            self.release(session["id"])
            raise
        return {"mode": "LIVE", "live_view": live, "message": "User logs in personally; session expires in 15 minutes"}

def controls(page):
    items = []
    for role in ("textbox", "combobox"):
        for loc in page.get_by_role(role).all():
            if loc.is_visible():
                items.append({"role": role, "label": loc.get_attribute("aria-label"), "id": loc.get_attribute("id")})
    # Visible labels supplement aria names without relying on private application state.
    return {"url": page.url, "title": page.title(), "controls": items,
            "visible_labels": page.locator("label").all_text_contents()}

def validate_plan(plan, approved):
    if not secrets.compare_digest(digest(plan), approved):
        raise ValueError("Plan approval hash mismatch")
    if not 0 <= time.time() - plan["created_at"] <= 1800:
        raise ValueError("Plan expired: observe page and rebuild")
    raw = Path(plan["attachment"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["attachment_sha256"]:
        raise ValueError("Attachment changed after review")
    return raw

def fill(page, plan, approved):
    raw = validate_plan(plan, approved)
    if canonical(page.url) != canonical(plan["url"]):
        raise ValueError("Page changed after review; inspect and rebuild plan")
    # Preflight every target before any writes.
    targets = []
    for field in plan["fields"]:
        label = field["label"]
        if SENSITIVE.search(label) or field["kind"] not in ("text", "select"):
            raise ValueError("Unsafe field")
        loc = page.get_by_label(label, exact=True)
        if loc.count() != 1 or not loc.is_visible() or not loc.is_enabled():
            raise ValueError(f"Field is absent, ambiguous or unavailable: {label}")
        tag = loc.evaluate("(el) => el.tagName.toLowerCase()")
        typ = (loc.get_attribute("type") or "text").lower()
        if field["kind"] == "select":
            if tag != "select" or field["value"] not in loc.locator("option").all_text_contents():
                raise ValueError("Native select option mismatch")
        elif tag not in ("input", "textarea") or (tag == "input" and typ not in ("text", "email", "tel", "number", "url")):
            raise ValueError("Unsupported text input")
        targets.append((field, loc))
    upload = page.get_by_label(plan["file_label"], exact=True)
    if upload.count() != 1 or upload.get_attribute("type") != "file" or not upload.is_enabled():
        raise ValueError("Observed file input unavailable")
    readback = []
    try:
        for field, loc in targets:
            if canonical(page.url) != canonical(plan["url"]):
                raise ValueError("Navigation during fill")
            if field["kind"] == "select":
                loc.select_option(label=field["value"])
                actual = loc.locator("option:checked").inner_text()
            else:
                loc.fill(field["value"])
                actual = loc.input_value()
            if actual != field["value"]:
                raise ValueError("Readback mismatch")
            readback.append({"label": field["label"], "matches": True})
        if canonical(page.url) != canonical(plan["url"]):
            raise ValueError("Navigation before upload")
        # Byte upload works when the browser runs remotely.
        name = Path(plan["attachment"]).name
        mime = "application/pdf" if name.lower().endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        upload.set_input_files({"name": name, "mimeType": mime, "buffer": raw})
        uploaded = upload.evaluate("(el) => Array.from(el.files).map(f => ({name:f.name,size:f.size}))")
        if uploaded != [{"name": name, "size": len(raw)}]:
            raise ValueError("Upload readback mismatch")
        return {"status": "filled_for_review", "fields": readback, "attachment": name, "submitted": False}
    except Exception:
        return {"status": "partial_fill", "verified_fields": readback, "submitted": False,
                "message": "Reinspect controls; do not assume completion or automatically retry"}

def browser_action(state_path, action, url=None, plan=None, approved=None):
    from playwright.sync_api import sync_playwright
    state = load(state_path)
    if int(time.time()) - state["created_at"] > 900:
        raise ValueError("Session expired")
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(state["connect_url"])
        if not browser.contexts or not browser.contexts[0].pages:
            raise ValueError("No active cloud page")
        pages = browser.contexts[0].pages
        if len(pages) != 1:
            raise ValueError("Multiple pages: user must close extra tabs before proceeding")
        page = pages[0]
        if action == "open":
            page.goto(valid_url(url), wait_until="domcontentloaded", timeout=30000)
            valid_url(page.url)
            return {"status":"opened","url":page.url,"live_view":state["live_view"]}
        valid_url(page.url)
        if action == "inspect":
            return {"url":page.url,"title":page.title(),"visible_text":page.locator("body").inner_text()[:18000],
                    "controls":controls(page),"message":"Contains private data; do not publish output"}
        if action == "fill":
            return fill(page, plan, approved)
        raise ValueError("Unknown browser action")

def record(ledger, plan, receipt):
    if not receipt.strip():
        raise ValueError("Actual observed receipt required")
    key = digest({"job": canonical(plan["url"]), "profile": plan["profile_fingerprint"]})
    path = Path(ledger)
    entries = load(path) if path.exists() else {}
    if key in entries:
        raise ValueError("Duplicate application")
    entries[key] = {"job": canonical(plan["url"]), "status": "submitted",
                    "receipt": receipt, "recorded_at": int(time.time()),
                    "attachment_sha256": plan["attachment_sha256"]}
    private_write(path, entries)
    return {"status": "recorded", "key": key}

def demo():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "data.pdf").write_bytes(b"%PDF-fictional-demo-only")
        (root / "product.pdf").write_bytes(b"%PDF-fictional-product-only")
        profile = {"confirmed": True, "facts": {"name": "示例候选人", "email": "sample@example.invalid"},
                   "sources": {"name": "fictional", "email": "fictional"},
                   "attachments": {"data": "data.pdf", "product": "product.pdf"}}
        mapping = {"fields": [{"label": "姓名", "key": "name", "required": True}], "file_label": "上传简历"}
        plan = make_plan(profile, mapping, "data", "https://www.zhaopin.com/jobdetail/DEMO.htm", root)
        record(root/"ledger.json", plan, "SIMULATED receipt; no employer contacted")
        return {"mode": "DEMO", "cloud_connected": False, "employer_submitted": False,
                "steps": ["fictional profile", "data attachment selected", "review plan", "simulated ledger"],
                "plan_sha": digest(plan)}

def serve(port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    token = secrets.token_urlsafe(32)
    html = (Path(__file__).parent.parent/"assets"/"demo.html").read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def send(self, code, body, mime="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", mime+"; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
        def authorized(self):
            return self.headers.get("X-Demo-Token") == token
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if urllib.parse.urlsplit(self.path).path != "/" or query.get("token") != [token]:
                self.send(403, b'{"error":"Private localhost link required"}')
                return
            self.send(200, html, "text/html")
        def do_POST(self):
            origin = self.headers.get("Origin")
            if not self.authorized() or (origin and origin != f"http://127.0.0.1:{self.server.server_port}"):
                self.send(403, b'{"error":"Forbidden"}')
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 10*1024*1024:
                    raise ValueError("Invalid upload length")
                raw = self.rfile.read(size)
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if urllib.parse.urlsplit(self.path).path != "/api/intake":
                    raise ValueError("Unknown endpoint")
                result = extract(query["name"][0], raw)
                self.send(200, dump(result).encode())
            except Exception:
                self.send(400, dump({"error": "Cannot extract file. Use PDF/DOCX under 10MB; scans need host OCR."}).encode())
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"DEMO ONLY http://127.0.0.1:{server.server_port}/?token={token}", flush=True)
    server.serve_forever()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo")
    s = sub.add_parser("intake"); s.add_argument("file")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8765)
    for command in ("cloud-start", "cloud-close", "cloud-open", "cloud-inspect", "cloud-fill"):
        s = sub.add_parser(command); s.add_argument("--state", required=True)
        if command == "cloud-open": s.add_argument("--url", required=True)
        if command == "cloud-fill":
            s.add_argument("--plan", required=True); s.add_argument("--approved-sha", required=True)
    s = sub.add_parser("plan")
    for key in ("profile", "mapping", "category", "url", "out"): s.add_argument("--"+key, required=True)
    s = sub.add_parser("record")
    for key in ("ledger", "plan", "receipt"): s.add_argument("--"+key, required=True)
    a = p.parse_args()
    try:
        if a.cmd == "demo": result = demo()
        elif a.cmd == "serve": serve(a.port); return
        elif a.cmd == "intake": result = extract(a.file, Path(a.file).read_bytes())
        elif a.cmd == "plan":
            result = make_plan(load(a.profile), load(a.mapping), a.category, a.url, Path(a.profile).resolve().parent)
            private_write(a.out, result); result = {"plan": result, "approved_sha": digest(result)}
        elif a.cmd == "record": result = record(a.ledger, load(a.plan), a.receipt)
        elif a.cmd == "cloud-start": result = Cloud().start(a.state)
        elif a.cmd == "cloud-close":
            state = load(a.state); Cloud().release(state["id"]); Path(a.state).unlink()
            result = {"status": "release_requested", "local_state_deleted": True}
        else:
            result = browser_action(a.state, a.cmd.removeprefix("cloud-"), getattr(a, "url", None),
                                    load(a.plan) if hasattr(a, "plan") else None, getattr(a, "approved_sha", None))
        print(dump(result))
        if isinstance(result, dict) and result.get("status") == "partial_fill": raise SystemExit(2)
    except Exception:
        # Exception traces may contain CDP credentials or personal field values.
        print(dump({"status": "blocked", "message": "Operation failed. Check configuration, observed labels, reviewed plan and session validity. No submission was performed by this runtime."}))
        raise SystemExit(1)

if __name__ == "__main__":
    main()
