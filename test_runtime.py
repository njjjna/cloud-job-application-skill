import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location("runtime", Path(__file__).resolve().parents[1]/"assistant.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root/"a.pdf").write_bytes(b"fake attachment for tests only")
        (self.root/"b.pdf").write_bytes(b"distinct product attachment")
        self.profile = {"confirmed": True, "facts": {"name": "Fictional"},
                        "sources": {"name": "fictional sample"},
                        "attachments": {"data": "a.pdf", "product": "b.pdf"}}
        self.mapping = {"fields": [{"label": "姓名", "key": "name", "required": True}], "file_label": "上传简历"}
        self.url = "https://www.zhaopin.com/jobdetail/DEMO.htm"
    def tearDown(self):
        self.tmp.cleanup()
    def plan(self, category="data"):
        return m.make_plan(self.profile, self.mapping, category, self.url, self.root)
    def test_attachment_selection(self):
        self.assertNotEqual(self.plan()["attachment_sha256"], self.plan("product")["attachment_sha256"])
    def test_profile_confirmation(self):
        self.profile["confirmed"] = False
        with self.assertRaises(ValueError): self.plan()
    def test_missing_required(self):
        self.profile["facts"] = {}
        with self.assertRaises(ValueError): self.plan()
    def test_missing_provenance(self):
        self.profile["sources"] = {}
        with self.assertRaises(ValueError): self.plan()
    def test_optional_not_invented(self):
        self.mapping["fields"].append({"label":"公司","key":"company"})
        self.assertEqual(len(self.plan()["fields"]),1)
    def test_duplicate_labels(self):
        self.mapping["fields"] *= 2
        with self.assertRaises(ValueError): self.plan()
    def test_sensitive_fields(self):
        for label in ("身份证号", "密码", "OTP", "健康状况"):
            self.mapping["fields"][0]["label"] = label
            with self.assertRaises(ValueError): self.plan()
    def test_url_boundaries(self):
        for url in ("http://zhaopin.com", "https://zhaopin.com.evil.test", "https://localhost", "https://u:p@zhaopin.com", "https://zhaopin.com:8443"):
            with self.assertRaises(ValueError): m.valid_url(url)
    def test_stale_plan(self):
        p=self.plan();p["created_at"]-=1801
        with self.assertRaises(ValueError):m.validate_plan(p,m.digest(p))
    def test_review_and_attachment_integrity(self):
        p=self.plan()
        with self.assertRaises(ValueError):m.validate_plan(p,"not-approved")
        (self.root/"a.pdf").write_bytes(b"changed")
        with self.assertRaises(ValueError):m.validate_plan(p,m.digest(p))
    def test_dedupe_preserves_job_identifiers(self):
        p=self.plan()
        ledger=self.root/"ledger.json"
        m.record(ledger,p,"fixture-only receipt")
        with self.assertRaises(ValueError):m.record(ledger,p,"duplicate")
        p["url"]+="?jobId=OTHER"
        m.record(ledger,p,"different job")
        self.assertEqual(len(m.load(ledger)),2)
    def test_private_file_permissions(self):
        path=self.root/"private.json";m.private_write(path,{"x":1})
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
    def test_docx_and_invalid_uploads(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            z.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Fictional Resume</w:t></w:r></w:p></w:body></w:document>')
        self.assertIn("Fictional Resume",m.extract("test.docx",b.getvalue())["text"])
        for name in ("a.exe","a.html"):
            with self.assertRaises(ValueError):m.extract(name,b"bad")
    def test_cloud_contract_no_paid_calls(self):
        with patch.dict(os.environ,{"BROWSERBASE_API_KEY":"fake","BROWSERBASE_PROJECT_ID":"fake"}):
            cloud=m.Cloud()
            with patch.object(cloud,"request",side_effect=[{"id":"fake-id","connectUrl":"wss://example.invalid"},{"debuggerFullscreenUrl":"https://example.invalid/live"}]) as req:
                result=cloud.start(self.root/"state.json")
                self.assertEqual(result["mode"],"LIVE")
                self.assertFalse(req.call_args_list[0].args[2]["browserSettings"]["solveCaptchas"])
                self.assertEqual(req.call_args_list[0].args[2]["timeout"],900)
                with self.assertRaises(ValueError):cloud.start(self.root/"state.json")
    def test_cloud_cleanup_on_debug_failure(self):
        with patch.dict(os.environ,{"BROWSERBASE_API_KEY":"fake","BROWSERBASE_PROJECT_ID":"fake"}):
            cloud=m.Cloud()
            with patch.object(cloud,"request",side_effect=[{"id":"fake-id"},RuntimeError("debug failure"),{}]) as req:
                with self.assertRaises(RuntimeError):cloud.start(self.root/"state.json")
                self.assertEqual(req.call_args_list[-1].args[1],"/sessions/fake-id")
    def test_demo_is_explicitly_simulated(self):
        self.assertFalse(m.demo()["employer_submitted"])

@unittest.skipUnless(os.environ.get("RUN_BROWSER_TESTS") == "1", "Opt-in browser fixture: requires a host permitting Chromium")
class BrowserFixtureTests(unittest.TestCase):
    setUp = WorkflowTests.setUp
    tearDown = WorkflowTests.tearDown
    plan = WorkflowTests.plan
    def test_actual_controls_and_upload(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium" if Path("/usr/bin/chromium").exists() else None,headless=True,args=["--no-sandbox"])
            page=browser.new_page()
            page.route("https://www.zhaopin.com/**",lambda route:route.fulfill(body='<label>姓名<input></label><label>上传简历<input type="file"></label><button onclick="window.submitted=true">提交</button>'))
            page.goto(self.url)
            p=self.plan()
            result=m.fill(page,p,m.digest(p))
            self.assertEqual(result["status"],"filled_for_review")
            self.assertEqual(page.get_by_label("姓名").input_value(),"Fictional")
            self.assertEqual(page.get_by_label("上传简历").evaluate("(e)=>e.files[0].name"),"a.pdf")
            self.assertFalse(page.evaluate("Boolean(window.submitted)"))
            page.goto(self.url+"?jobId=OTHER")
            with self.assertRaises(ValueError):m.fill(page,p,m.digest(p))
            browser.close()


class FakeControl:
    def __init__(self, kind="text", broken=False):
        self.kind=kind; self.value=""; self.broken=broken; self.upload=None
    def count(self):return 1
    def is_visible(self):return True
    def is_enabled(self):return True
    def get_attribute(self, key):return self.kind if key=="type" else None
    def evaluate(self, code):
        if "tagName" in code:return "input"
        return [{"name":self.upload["name"],"size":len(self.upload["buffer"])}]
    def fill(self, value):
        if self.broken:raise RuntimeError("simulated network/page failure")
        self.value=value
    def input_value(self):return self.value
    def set_input_files(self, value):self.upload=value

class FakePage:
    def __init__(self,url):
        self.url=url;self.name=FakeControl();self.email=FakeControl(broken=True);self.file=FakeControl("file")
    def get_by_label(self,label,exact=True):
        return {"姓名":self.name,"邮箱":self.email,"上传简历":self.file}[label]

class FillFailureTests(unittest.TestCase):
    setUp=WorkflowTests.setUp
    tearDown=WorkflowTests.tearDown
    plan=WorkflowTests.plan
    def test_fill_does_not_submit_and_checks_upload(self):
        page=FakePage(self.url);p=self.plan()
        result=m.fill(page,p,m.digest(p))
        self.assertEqual(result["status"],"filled_for_review")
        self.assertFalse(result["submitted"])
        self.assertEqual(page.file.upload["buffer"],(self.root/"a.pdf").read_bytes())
    def test_partial_failure_keeps_verified_fields(self):
        self.profile["facts"]["email"]="sample@example.invalid"
        self.profile["sources"]["email"]="fictional"
        self.mapping["fields"].append({"label":"邮箱","key":"email","required":True})
        page=FakePage(self.url);p=self.plan()
        result=m.fill(page,p,m.digest(p))
        self.assertEqual(result["status"],"partial_fill")
        self.assertEqual(len(result["verified_fields"]),1)
        self.assertIsNone(page.file.upload)
    def test_changed_page_prevents_all_writes(self):
        page=FakePage(self.url+"?jobId=another");p=self.plan()
        with self.assertRaises(ValueError):m.fill(page,p,m.digest(p))
        self.assertEqual(page.name.value,"")

if __name__=="__main__":unittest.main()
