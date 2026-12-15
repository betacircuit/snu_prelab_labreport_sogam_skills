"""eTL(Canvas) 제출 자동화. 실제 사이트 대신 127.0.0.1의 가짜 Canvas 서버만 쓴다."""
import json
import re
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "snu-report-core/scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import etl
import submission
import test_submission

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 11, 13, 18, 0, tzinfo=KST)
CSRF = "tok/+="


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeCanvas(ThreadingHTTPServer):
    """Canvas API 중 제출에 쓰는 부분만 흉내 낸다. 업로드 주소는 Canvas 밖 저장소처럼 쿠키 없이 받는다."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server_address[1]}"
        self.log = []
        self.courses = [
            {"id": 7, "name": "2026-1 회로 이론 및 실험 (001)"},
            {"id": 10, "name": "2026-2 회로 이론 및 실험 (001)"},
            {"id": 11, "name": "2026-2 논리설계 및 실험 (002)"},
            {"id": 12, "name": "2026-2 기초전자기학 및 연습 (002)"},
        ]
        due = iso(NOW + timedelta(days=5))
        self.assignments = {
            10: [self.assignment(20, "15단원 예비 실험 및 실험 보고서 제출", due),
                 self.assignment(21, "5단원 예비 실험 및 실험 보고서 제출", due),
                 self.assignment(22, "14단원 예비 실험 및 실험 보고서 제출", due)],
            11: [self.assignment(30, "Lab05 Prelab", due), self.assignment(31, "Lab05 결과보고서", due),
                 self.assignment(32, "Lab15 Prelab", due)],
            12: [self.assignment(40, "실습1", due, ["zip"])],
            7: [self.assignment(50, "15단원 예비 실험 및 실험 보고서 제출", due)],
        }
        self.submissions = {}
        self.files = {}
        self.uploads = {}

    @staticmethod
    def assignment(aid, name, due, ext=("pdf",)):
        return {"id": aid, "name": name, "due_at": due, "lock_at": None, "locked_for_user": False,
                "submission_types": ["online_upload"], "allowed_extensions": list(ext), "allowed_attempts": -1}

    def find(self, aid):
        return next(a for items in self.assignments.values() for a in items if a["id"] == aid)

    def sub(self, aid):
        return self.submissions.setdefault(aid, {"assignment_id": aid, "workflow_state": "unsubmitted",
                                                 "submitted_at": None, "attempt": None, "attachments": []})

    def add_file(self, name, data):
        fid = 900 + len(self.files)
        used = {f["display_name"] for f in self.files.values()}
        display = name
        while display in used:
            stem, dot, ext = name.rpartition(".")
            display = f"{stem}-{sum(1 for u in used if u.startswith(stem))}{dot}{ext}"
        self.files[fid] = {"id": fid, "display_name": display, "filename": display, "size": len(data),
                           "content-type": "application/octet-stream", "data": data,
                           "url": f"{self.base}/files/{fid}/download?verifier=v{fid}"}
        return self.files[fid]

    def public(self, f):
        return {k: v for k, v in f.items() if k != "data"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    @property
    def canvas(self) -> FakeCanvas:
        return self.server

    def cookies(self):
        out = {}
        for part in (self.headers.get("Cookie") or "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                out[k] = v
        return out

    def authed(self):
        return self.cookies().get("canvas_session") == "ok"

    def send(self, code, body=None, headers=()):
        data = b"" if body is None else (body if isinstance(body, bytes) else
                                          ("while(1);" + json.dumps(body)).encode())
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        c = self.canvas
        url = urlparse(self.path)
        c.log.append(("GET", url.path, dict(self.headers)))
        if url.path == "/":
            return self.send(200, b"<html>login</html>", [("Set-Cookie", "canvas_session=ok; Path=/"),
                                                          ("Set-Cookie", "_csrf_token=tok%2F%2B%3D; Path=/")])
        if url.path.startswith("/blob/"):
            return self.send(200, c.files[int(url.path.split("/")[2])]["data"])
        if url.path.startswith("/files/"):
            fid = int(url.path.split("/")[2])
            return self.send(302, headers=[("Location", f"{c.base}/blob/{fid}")])
        if url.path == "/api/v1/users/self":   # 실제 eTL은 로그인 전 users/self만 404, 나머지는 401
            return self.send(200, {"id": 1, "name": "Test"}) if self.authed() else self.send(
                404, {"errors": [{"message": "The specified resource does not exist."}]})
        if not self.authed():
            return self.send(401, {"status": "인증되지 않음", "errors": [{"message": "사용자 인증 필요"}]})
        if url.path == "/api/v1/courses":
            page = int(parse_qs(url.query).get("page", ["1"])[0])
            items = c.courses[:2] if page == 1 else c.courses[2:]
            link = [("Link", f'<{c.base}/api/v1/courses?page=2&per_page=2>; rel="next"')] if page == 1 else []
            return self.send(200, items, link)
        m = re.fullmatch(r"/api/v1/courses/(\d+)/assignments", url.path)
        if m:
            return self.send(200, c.assignments.get(int(m[1]), []))
        m = re.fullmatch(r"/api/v1/courses/(\d+)/assignments/(\d+)", url.path)
        if m:
            return self.send(200, c.find(int(m[2])))
        m = re.fullmatch(r"/api/v1/courses/(\d+)/assignments/(\d+)/submissions/self", url.path)
        if m:
            s = dict(c.sub(int(m[2])))
            s["attachments"] = [c.public(c.files[i]) for i in s["attachments"]]
            return self.send(200, s)
        if url.path == "/api/v1/announcements":
            assert parse_qs(url.query)["context_codes[]"] == ["course_10"]
            return self.send(200, [{"title": "15단원 정정", "posted_at": iso(NOW - timedelta(days=1)),
                                    "message": "<p>보고서는 <b>단일 PDF</b>로</p>"}])
        m = re.fullmatch(r"/api/v1/files/(\d+)/create_success", url.path)
        if m:
            return self.send(200, c.public(c.files[int(m[1])]))
        return self.send(404, {"errors": [{"message": "not found"}]})

    def do_POST(self):
        c = self.canvas
        url = urlparse(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        c.log.append(("POST", url.path, dict(self.headers)))
        if url.path.startswith("/upload/"):
            # Canvas 밖 저장소: 쿠키를 받으면 안 되고, 파일 칸은 맨 마지막이어야 한다
            assert "Cookie" not in self.headers, "업로드 저장소에 eTL 쿠키를 보냄"
            names = re.findall(rb'[; ]name="([^"]+)"', body)
            assert names and names[-1] == b"file", names
            boundary = self.headers["Content-Type"].split("boundary=")[1].encode()
            part = [p for p in body.split(b"--" + boundary) if b'name="file"' in p][0]
            data = part.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
            name = c.uploads[url.path.split("/")[2]]
            f = c.add_file(name, data)
            return self.send(303, headers=[("Location", f"{c.base}/api/v1/files/{f['id']}/create_success?uuid=u")])
        if not self.authed():
            return self.send(401, {"errors": [{"message": "user authorization required"}]})
        if self.headers.get("X-CSRF-Token") != CSRF:
            return self.send(422, {"errors": [{"message": "invalid authenticity token"}]})
        form = parse_qs(body.decode())
        m = re.fullmatch(r"/api/v1/courses/(\d+)/assignments/(\d+)/submissions/self/files", url.path)
        if m:
            key = f"u{len(c.uploads)}"
            c.uploads[key] = form["name"][0]
            return self.send(200, {"upload_url": f"{c.base}/upload/{key}", "file_param": "file",
                                   "upload_params": {"key": "tmp/" + key, "policy": "p", "x-amz-signature": "s"}})
        m = re.fullmatch(r"/api/v1/courses/(\d+)/assignments/(\d+)/submissions", url.path)
        if m:
            assert form["submission[submission_type]"] == ["online_upload"]
            s = c.sub(int(m[2]))
            s.update(workflow_state="submitted", submitted_at=iso(NOW), attempt=(s["attempt"] or 0) + 1,
                     attachments=[int(i) for i in form["submission[file_ids][]"]])
            return self.send(201, {**s, "attachments": [c.public(c.files[i]) for i in s["attachments"]]})
        return self.send(404, {"errors": [{"message": "not found"}]})


class EtlTests(unittest.TestCase):
    setUp_lab = test_submission.SubmissionTests.setUp
    make_lab = test_submission.SubmissionTests.make_lab
    deliver = test_submission.SubmissionTests.deliver

    def setUp(self):
        self.setUp_lab()
        self.server = FakeCanvas()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.canvas = etl.Canvas(self.server.base)
        self.canvas.session.cookies.set("canvas_session", "ok", domain="127.0.0.1", path="/")
        self.canvas.session.cookies.set("_csrf_token", "tok%2F%2B%3D", domain="127.0.0.1", path="/")

    def prepared_circuit(self, chapter=15):
        self.make_lab()
        (self.lab / "meta.yaml").write_text(f"lab: 5\ntextbook_experiment: {chapter}\n", encoding="utf8")
        self.lab = self.lab.rename(self.lab.with_name("lab05"))
        self.deliver("prelab")
        self.deliver("report")
        return submission.submission(self.lab, "combined", prepare=True)

    def posts(self):
        return [p for method, p, _ in self.server.log if method == "POST"]

    def test_no_session_means_login_required(self):
        anonymous = etl.Canvas(self.server.base)
        with self.assertRaises(etl.LoginRequired):
            anonymous.me()

    def test_state_file_cookies_are_scoped_to_etl(self):
        state = self.root / "state.json"
        state.write_text(json.dumps({"cookies": [
            {"name": "canvas_session", "value": "ok", "domain": "127.0.0.1", "path": "/", "expires": -1},
            {"name": "other", "value": "x", "domain": ".example.com", "path": "/", "expires": -1}]}), encoding="utf8")
        canvas = etl.Canvas.from_state(self.server.base, state)
        self.assertEqual(canvas.me()["name"], "Test")
        self.assertEqual({c.name for c in canvas.session.cookies}, {"canvas_session"})

    def test_find_uses_textbook_chapter_current_term_and_caches(self):
        self.prepared_circuit()
        found = etl.find_assignment(self.canvas, self.lab, "combined", today=NOW.date())
        self.assertEqual((found["course_id"], found["assignment_id"]), (10, 20))
        self.assertTrue(found["url"].endswith("/courses/10/assignments/20"))
        self.server.assignments[10].append(FakeCanvas.assignment(23, "15단원 예비 실험 및 실험 보고서 재제출", None))
        again = etl.find_assignment(self.canvas, self.lab, "combined", today=NOW.date())
        self.assertEqual(again["assignment_id"], 20)   # 처음 고른 과제를 기록에서 다시 쓴다

    def test_ambiguous_or_missing_assignment_stops_with_candidates(self):
        self.prepared_circuit()
        self.server.assignments[10].append(FakeCanvas.assignment(23, "15단원 예비 실험 및 실험 보고서 재제출", None))
        with self.assertRaises(etl.AssignmentChoice) as ctx:
            etl.find_assignment(self.canvas, self.lab, "combined", today=NOW.date())
        self.assertEqual(len(ctx.exception.candidates), 2)
        (self.lab / "meta.yaml").write_text("lab: 5\ntextbook_experiment: 99\n", encoding="utf8")
        with self.assertRaises(etl.AssignmentChoice) as ctx:
            etl.find_assignment(self.canvas, self.lab, "combined", today=NOW.date())
        self.assertFalse(ctx.exception.candidates)

    def test_logic_prelab_and_report_are_distinct(self):
        lab = self.root / "courses/logic/lab05"
        lab.mkdir(parents=True)
        (lab / "meta.yaml").write_text("lab: 5\n", encoding="utf8")
        self.assertEqual(etl.find_assignment(self.canvas, lab, "prelab", today=NOW.date())["assignment_id"], 30)
        self.assertEqual(etl.find_assignment(self.canvas, lab, "report", today=NOW.date())["assignment_id"], 31)

    def test_dry_run_checks_everything_but_sends_nothing(self):
        record = self.prepared_circuit()
        result = etl.submit(self.canvas, self.lab, "combined", yes=False, now=NOW)
        self.assertEqual(result["state"], "제출 대기")
        self.assertEqual(result["file"], record["file"])
        self.assertEqual(result["assignment"], "15단원 예비 실험 및 실험 보고서 제출")
        self.assertFalse(self.posts())

    def test_submit_uploads_verifies_download_and_writes_receipt(self):
        record = self.prepared_circuit()
        shots = []
        result = etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW,
                            screenshot=lambda url, out: shots.append((url, out)) or out.write_bytes(b"png"))
        self.assertEqual(result["state"], "제출 확인")
        self.assertEqual((result["attempt"], result["sha256"]), (1, record["sha256"]))
        self.assertTrue(result["download_matches"])
        self.assertEqual(result["submitted_at"], "2026-11-13T18:00:00+09:00")
        receipt = Path(result["receipt"])
        self.assertEqual(receipt.parent, self.lab / "submitted" / "2026-11-13")
        saved = json.loads(receipt.read_text(encoding="utf8"))
        self.assertEqual(saved["etl_name"], Path(record["file"]).name)
        self.assertTrue(Path(saved["downloaded"]).is_file())
        self.assertEqual(shots[0][0], self.server.base + "/courses/10/assignments/20")
        csrf = [h.get("X-CSRF-Token") for m, p, h in self.server.log if m == "POST" and p.startswith("/api/")]
        self.assertEqual(set(csrf), {CSRF})

    def test_identical_submission_is_not_sent_again(self):
        self.prepared_circuit()
        etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW, screenshot=None)
        before = len(self.posts())
        result = etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW, screenshot=None)
        self.assertEqual(result["state"], "이미 접수")
        self.assertEqual(len(self.posts()), before)
        renewed = etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW, screenshot=None, new_attempt=True)
        self.assertEqual(renewed["attempt"], 2)
        self.assertNotEqual(renewed["etl_name"], Path(renewed["file"]).name)   # eTL이 이름 뒤에 -1을 붙인다
        self.assertTrue(renewed["download_matches"])

    def test_unreviewed_file_is_refused_before_any_request(self):
        self.prepared_circuit()
        (self.lab / "build/qa/submission-combined.json").unlink()
        with self.assertRaises(ValueError):
            etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW)
        self.assertFalse(self.server.log)

    def test_assignment_rules_block_upload(self):
        self.prepared_circuit()
        target = self.server.find(20)
        target["allowed_extensions"] = ["zip"]
        with self.assertRaisesRegex(etl.EtlError, "형식"):
            etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW)
        target["allowed_extensions"] = ["pdf"]
        target["due_at"] = iso(NOW - timedelta(hours=1))
        with self.assertRaisesRegex(etl.EtlError, "마감"):
            etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW)
        late = etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW, allow_late=True, screenshot=None)
        self.assertEqual(late["state"], "제출 확인")
        target["lock_at"] = iso(NOW - timedelta(minutes=1))
        with self.assertRaisesRegex(etl.EtlError, "잠김"):
            etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW, allow_late=True, new_attempt=True)
        self.assertEqual(len(self.posts()), 3)   # 늦은 제출 한 번(예약·전송·제출)뿐

    def test_notices_and_assignment_text_are_plain_text(self):
        self.prepared_circuit()
        self.server.find(20)["description"] = "<p>제출 형식: <b>단일 PDF</b></p>"
        notes = etl.notices(self.canvas, self.lab, "combined", now=NOW)
        self.assertEqual(notes["notices"][0]["title"], "15단원 정정")
        self.assertEqual(notes["notices"][0]["text"], "보고서는 단일 PDF로")
        plan = etl.submit(self.canvas, self.lab, "combined", now=NOW)
        self.assertEqual(plan["instructions"], "제출 형식: 단일 PDF")

    def test_status_reads_current_attempt_and_compares_download(self):
        record = self.prepared_circuit()
        self.assertEqual(etl.status(self.canvas, self.lab, "combined", today=NOW.date())["workflow_state"], "unsubmitted")
        etl.submit(self.canvas, self.lab, "combined", yes=True, now=NOW, screenshot=None)
        state = etl.status(self.canvas, self.lab, "combined", download=True, today=NOW.date())
        self.assertEqual((state["attempt"], state["attachments"][0]["sha256"]), (1, record["sha256"]))
        self.assertTrue(state["matches_prepared"])


class CliTests(unittest.TestCase):
    """에이전트가 실제로 부르는 명령줄: JSON 출력과 종료 코드."""
    setUp_lab, make_lab, deliver = EtlTests.setUp_lab, EtlTests.make_lab, EtlTests.deliver
    setUp, prepared_circuit, posts = EtlTests.setUp, EtlTests.prepared_circuit, EtlTests.posts

    def run_cli(self, *args, state=True):
        import os
        import subprocess
        path = self.root / "state.json"
        path.write_text(json.dumps({"cookies": [
            {"name": "canvas_session", "value": "ok", "domain": "127.0.0.1", "path": "/"},
            {"name": "_csrf_token", "value": "tok%2F%2B%3D", "domain": "127.0.0.1", "path": "/"}]}), encoding="utf8")
        if not state:
            path.unlink()
        env = {**os.environ, "SNU_ETL_BASE": self.server.base, "SNU_ETL_STATE": str(path), "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, str(ROOT / "snu-report-core/scripts/etl.py"), *args], cwd=self.root,
                           env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        return r.returncode, json.loads(r.stdout)

    def test_exit_codes_and_dry_run(self):
        self.prepared_circuit()
        code, out = self.run_cli("submit", str(self.lab), "combined", state=False)
        self.assertEqual(code, 4)
        self.assertIn("login", out["error"])
        self.server.assignments[10].append(FakeCanvas.assignment(23, "15단원 예비 실험 및 실험 보고서 재제출", None))
        code, out = self.run_cli("find", str(self.lab), "combined")
        self.assertEqual((code, len(out["candidates"])), (3, 2))
        url = out["candidates"][0]["url"]
        self.server.find(20)["due_at"] = iso(datetime.now(KST) + timedelta(days=5))   # 명령줄은 실제 시각을 쓴다
        code, out = self.run_cli("submit", str(self.lab), "combined", "--assignment", url)
        self.assertEqual((code, out.get("state")), (0, "제출 대기"), out)
        self.assertFalse(self.posts())


@unittest.skipUnless(etl.playwright_available(), "playwright 없음")
class BrowserLoginTests(unittest.TestCase):
    def test_login_saves_state_that_requests_can_use(self):
        server = FakeCanvas()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state.json"
            user = etl.browser_login(server.base, state, wait=20, headless=True)
            self.assertEqual(user["name"], "Test")
            canvas = etl.Canvas.from_state(server.base, state)
            self.assertEqual(canvas.me()["id"], 1)


if __name__ == "__main__":
    unittest.main()
