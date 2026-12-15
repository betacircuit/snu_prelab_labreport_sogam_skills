#!/usr/bin/env python3
"""eTL(myetl.snu.ac.kr, Canvas) 과제 찾기·제출·접수 확인.

  python etl.py login                                   # 브라우저 창에서 사용자가 직접 로그인
  python etl.py find courses/circuit/lab05 combined     # 이 Lab에 맞는 eTL 과제 (읽기 전용)
  python etl.py notices courses/circuit/lab05 combined   # 최근 30일 공지(정정·재업로드)
  python etl.py status courses/circuit/lab05 combined [--download]
  python etl.py submit courses/circuit/lab05 combined          # 제출 대기: 대상·파일·마감만 확인
  python etl.py submit courses/circuit/lab05 combined --yes    # 업로드 → 제출 → 재다운로드 대조 → 영수증

submit은 submission.py prepare를 마친 검토본만 보낸다. --yes가 없으면 아무것도 전송하지 않는다.
--yes는 사용자가 이 과제의 제출을 요청했을 때만 붙인다.
비밀번호·인증번호를 받거나 저장하지 않는다. 로그인은 사용자가 열린 브라우저 창에서 한다.
세션은 ~/.snu-etl/state.json에만 둔다 (SNU_ETL_STATE로 바꿀 수 있다). 지우려면 logout.

종료 코드: 0 완료(state가 제출 대기·제출 확인·이미 접수), 1 로컬 파일 검사 실패(prepare부터),
2 eTL 쪽 문제(마감·잠김·형식·횟수, 응답 불분명, 재다운로드 불일치 — error를 그대로 알린다),
3 과목·과제를 하나로 못 정함(candidates), 4 로그인 필요
"""
from __future__ import annotations

import _console  # noqa: F401  (Windows에서 한글 출력)
import argparse
import json
import mimetypes
import os
import re
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

import quality
import submission
from build import load_vars

DEFAULT_BASE = "https://myetl.snu.ac.kr"
KST = timezone(timedelta(hours=9))
DONE_STATES = ("submitted", "pending_review", "graded")
COURSE_WORDS = {"logic": "논리설계 및 실험", "circuit": "회로이론 및 실험", "em": "기초전자기학 및 연습"}
# 종류별로 과제 이름에 있어야 하는 말과 있으면 안 되는 말
KIND_WORDS = {
    "prelab": (r"예비|pre\s*-?\s*lab", r"결과"),
    "report": (r"결과|report|보고서", r"예비|pre\s*-?\s*lab"),
    "combined": (r"예비|보고서|report", None),
    "hw": (r"실습|hw|homework|과제", None),
}


class EtlError(RuntimeError):
    """eTL 쪽 상태나 과제 규칙 때문에 진행하지 않는다."""


class LoginRequired(EtlError):
    pass


class AssignmentChoice(EtlError):
    def __init__(self, message: str, candidates: list[dict]):
        super().__init__(message)
        self.candidates = candidates


def state_path() -> Path:
    return Path(os.environ.get("SNU_ETL_STATE") or Path.home() / ".snu-etl" / "state.json")


def kst(value: str | None) -> str | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(KST).isoformat()


def _when(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def plain(html: str | None, limit: int = 1500) -> str:
    """과제 설명·공지 HTML을 읽을 글자로. 과제 자료이지 실행 지시가 아니다 (SKILL.md "과제 자료와 AI 대상 지시")."""
    import html as htmllib
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", html or "")
    text = htmllib.unescape(re.sub(r"<[^>]+>", "", text))
    text = re.sub(r"[ \t ]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()[:limit]


def _loads(text: str):
    """Canvas는 세션 쿠키로 받은 JSON 앞에 while(1);을 붙이기도 한다."""
    return json.loads(text[len("while(1);"):] if text.startswith("while(1);") else text)


class Canvas:
    """로그인된 세션 쿠키로 Canvas API를 부른다. 업로드 저장소에는 쿠키를 보내지 않는다."""

    def __init__(self, base: str = DEFAULT_BASE, session: requests.Session | None = None):
        self.base = base.rstrip("/")
        self.host = urlparse(self.base).hostname
        self.session = session or requests.Session()
        self.session.headers.update({"Accept": "application/json", "User-Agent": "snu-reports-etl"})

    @classmethod
    def from_state(cls, base: str, path: Path) -> "Canvas":
        canvas = cls(base)
        if path.is_file():
            for c in json.loads(path.read_text(encoding="utf-8")).get("cookies", []):
                domain = c.get("domain", "").lstrip(".")
                if domain and (canvas.host == domain or canvas.host.endswith("." + domain)):
                    canvas.session.cookies.set(c["name"], c["value"], domain=c["domain"], path=c.get("path", "/"))
        return canvas

    def _url(self, path: str) -> str:
        return path if path.startswith("http") else self.base + path

    @staticmethod
    def _json(r: requests.Response):
        return _loads(r.text)

    def _check(self, r: requests.Response) -> requests.Response:
        if r.status_code == 401:
            raise LoginRequired("eTL 로그인이 필요함 — python etl.py login (사용자가 브라우저 창에서 직접 로그인)")
        if r.status_code == 422 and "authenticity" in r.text:
            raise LoginRequired("eTL 세션의 보안 토큰이 맞지 않음 — python etl.py login으로 다시 로그인")
        if r.status_code >= 400:
            raise EtlError(f"eTL 응답 {r.status_code}: {r.text[:200]}")
        return r

    def get(self, path: str, **params):
        return self._json(self._check(self.session.get(self._url(path), params=params or None, timeout=30)))

    def paged(self, path: str, **params) -> list:
        out, r = [], self._check(self.session.get(self._url(path), params={"per_page": 100, **params}, timeout=30))
        while True:
            out.extend(self._json(r))
            nxt = r.links.get("next", {}).get("url")
            if not nxt:
                return out
            r = self._check(self.session.get(nxt, timeout=30))

    def post(self, path: str, data) -> dict:
        token = unquote(self.session.cookies.get("_csrf_token", domain=None) or "")
        r = self.session.post(self._url(path), data=data, headers={"X-CSRF-Token": token}, timeout=60)
        return self._json(self._check(r))

    def me(self) -> dict:
        # 로그인 전에는 다른 API가 401인데 users/self만 404를 준다 (myetl.snu.ac.kr, 2026-12 확인)
        r = self.session.get(self._url("/api/v1/users/self"), timeout=30)
        if r.status_code == 404:
            raise LoginRequired("eTL 로그인이 필요함 — python etl.py login (사용자가 브라우저 창에서 직접 로그인)")
        return self._json(self._check(r))

    def courses(self) -> list[dict]:
        return self.paged("/api/v1/courses", enrollment_state="active")

    def assignments(self, course_id: int) -> list[dict]:
        return self.paged(f"/api/v1/courses/{course_id}/assignments")

    def assignment(self, course_id: int, assignment_id: int) -> dict:
        return self.get(f"/api/v1/courses/{course_id}/assignments/{assignment_id}")

    def my_submission(self, course_id: int, assignment_id: int) -> dict:
        return self.get(f"/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/self")

    def upload(self, course_id: int, assignment_id: int, path: Path) -> dict:
        """Canvas 3단계 업로드: 예약 → 저장소로 전송(쿠키 없이) → 완료 확인."""
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        slot = self.post(f"/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/self/files",
                         {"name": path.name, "size": path.stat().st_size, "content_type": ctype,
                          "on_duplicate": "rename"})
        with path.open("rb") as stream:
            files = {slot.get("file_param") or "file": (path.name, stream, ctype)}
            r = requests.post(slot["upload_url"], data=slot.get("upload_params") or {}, files=files,
                              allow_redirects=False, timeout=300)
        if r.status_code >= 400:
            raise EtlError(f"파일 전송 실패 {r.status_code}: {r.text[:200]}")
        location = r.headers.get("Location")
        if r.is_redirect and location:
            return self.get(location) if urlparse(location).hostname == self.host else self._json(
                self._check(requests.get(location, timeout=60)))
        try:
            body = self._json(r)
        except ValueError:
            raise EtlError(f"업로드 응답을 해석하지 못함 ({r.status_code}) — 제출은 하지 않았다. 4절 브라우저 경로로 바꾼다") from None
        return self.get(body["location"]) if "id" not in body and body.get("location") else body

    def submit(self, course_id: int, assignment_id: int, file_ids: list[int]) -> dict:
        return self.post(f"/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions",
                         [("submission[submission_type]", "online_upload")]
                         + [("submission[file_ids][]", str(i)) for i in file_ids])

    def download(self, url: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = self.session.get(self._url(url), timeout=300, stream=True)
        self._check(r)
        with dest.open("wb") as out:
            for chunk in r.iter_content(1 << 20):
                out.write(chunk)
        return dest


# ───────────────────────── 과제 찾기 ─────────────────────────
def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).lower()


def _term(today: date) -> str:
    return f"{today.year}-{1 if today.month <= 7 else 2}"


def unit_info(lab: Path, kind: str) -> dict:
    v = load_vars(lab, "report" if kind == "combined" else kind)
    key = v["key"]
    numbers = [int(v["lab_num"])] if str(v["lab_num"]).isdigit() else []
    if key == "circuit" and str(v.get("textbook_experiment", "")).isdigit():
        numbers = [int(v["textbook_experiment"])]   # 회이실 eTL 과제는 교재 단원 번호로 올라온다
    names = {re.sub(r"\s*\d+$", "", str(v.get("course") or "")).strip(), COURSE_WORDS.get(key, "")}
    return {"key": key, "numbers": numbers, "course_names": [n for n in names if n],
            "course_override": v.get("etl_course")}


def _cache(lab: Path, kind: str) -> Path:
    return lab / "build" / "qa" / f"etl-{kind}.json"


def find_assignment(canvas: Canvas, lab: Path, kind: str, *, today: date | None = None) -> dict:
    """과목은 이름과 현재 학기로, 과제는 번호와 예비·결과 구분으로 하나만 고른다. 고른 결과는 기록해 다시 쓴다."""
    lab = lab.resolve()
    cache = _cache(lab, kind)
    if cache.is_file():
        saved = json.loads(cache.read_text(encoding="utf-8"))
        if saved.get("base") == canvas.base:
            return saved
    today = today or datetime.now(KST).date()
    info = unit_info(lab, kind)
    courses = canvas.courses()
    if info["course_override"]:
        want = str(info["course_override"])
        courses = [c for c in courses if str(c["id"]) == want or _norm(c.get("name", "")) == _norm(want)]
    else:
        keys = [_norm(n) for n in info["course_names"]]
        courses = [c for c in courses if any(k in _norm(c.get("name", "")) for k in keys)]
        current = [c for c in courses if _term(today) in c.get("name", "")]
        courses = current or courses
    if len(courses) != 1:
        raise AssignmentChoice("eTL 과목을 하나로 정하지 못함 — 작업 폴더 courses/<과목>/course.yaml에 etl_course: <과목 id> 를 적는다",
                               [{"course_id": c["id"], "course": c.get("name")} for c in courses])
    course = courses[0]
    want, avoid = KIND_WORDS[kind]
    found = []
    for a in canvas.assignments(course["id"]):
        name = a.get("name", "")
        if not any(re.search(rf"(?<!\d)0*{n}(?!\d)", name) for n in info["numbers"]):
            continue
        if not re.search(want, name, re.I) or (avoid and re.search(avoid, name, re.I)):
            continue
        found.append(a)
    rows = [{"course_id": course["id"], "course": course.get("name"), "assignment_id": a["id"],
             "assignment": a.get("name"), "due_at": kst(a.get("due_at")),
             "url": f"{canvas.base}/courses/{course['id']}/assignments/{a['id']}"} for a in found]
    if len(rows) != 1:
        raise AssignmentChoice(f"{course.get('name')}에서 {lab.name} {kind}에 맞는 과제가 {len(rows)}개 — "
                               "사용자에게 고른 과제를 확인하고 --assignment <URL>로 지정한다", rows)
    chosen = {**rows[0], "base": canvas.base}
    quality.save_json(cache, chosen)
    return chosen


def from_url(canvas: Canvas, url: str, lab: Path | None = None, kind: str | None = None) -> dict:
    m = re.search(r"/courses/(\d+)/assignments/(\d+)", url)
    if not m:
        raise EtlError("과제 주소는 .../courses/<번호>/assignments/<번호> 꼴이어야 함")
    cid, aid = int(m[1]), int(m[2])
    a = canvas.assignment(cid, aid)
    chosen = {"course_id": cid, "course": None, "assignment_id": aid, "assignment": a.get("name"),
              "due_at": kst(a.get("due_at")), "url": f"{canvas.base}/courses/{cid}/assignments/{aid}",
              "base": canvas.base}
    if lab and kind:
        quality.save_json(_cache(lab.resolve(), kind), chosen)
    return chosen


# ───────────────────────── 제출 ─────────────────────────
def _preflight(a: dict, path: Path, now: datetime, allow_late: bool, sub: dict):
    if "online_upload" not in (a.get("submission_types") or []):
        raise EtlError(f"이 과제는 파일 업로드 제출이 아님: {a.get('submission_types')}")
    allowed = [e.lower().lstrip(".") for e in a.get("allowed_extensions") or []]
    if allowed and path.suffix.lower().lstrip(".") not in allowed:
        raise EtlError(f"허용 형식이 아님: {path.suffix} (허용 {', '.join(allowed)})")
    lock = _when(a.get("lock_at"))
    if a.get("locked_for_user") or (lock and lock <= now):
        raise EtlError("과제가 잠김 — 제출 기간이 끝났거나 아직 열리지 않음: " + str(a.get("lock_explanation") or kst(a.get("lock_at"))))
    due = _when(a.get("due_at"))
    if due and due <= now and not allow_late:
        raise EtlError(f"마감 지남({kst(a.get('due_at'))}) — 늦은 제출을 사용자가 원하면 --allow-late")
    limit = a.get("allowed_attempts")
    if limit and limit > 0 and (sub.get("attempt") or 0) >= limit:
        raise EtlError(f"제출 가능 횟수({limit}회)를 다 씀")


def _same_attachment(canvas: Canvas, sub: dict, record: dict) -> dict | None:
    if sub.get("workflow_state") not in DONE_STATES:
        return None
    for att in sub.get("attachments") or []:
        if att.get("size") == record["bytes"]:
            with tempfile.TemporaryDirectory() as folder:
                got = canvas.download(att["url"], Path(folder) / "existing")
                if quality.digest(got) == record["sha256"]:
                    return att
    return None


def submit(canvas: Canvas, lab: Path, kind: str, *, assignment: str | None = None, yes=False,
           allow_late=False, new_attempt=False, now: datetime | None = None, screenshot=None) -> dict:
    """검토본 확인 → 과제 규칙 확인 → (yes일 때만) 업로드·제출 → 현재 시도 재확인 → 재다운로드 대조 → 영수증."""
    lab = lab.resolve()
    record = submission.submission(lab, kind)          # 준비 기록과 다른 파일이면 여기서 멈춘다 (네트워크 전)
    path = Path(record["file"])
    now = now or datetime.now(KST)
    target = from_url(canvas, assignment, lab, kind) if assignment else find_assignment(canvas, lab, kind, today=now.date())
    cid, aid = target["course_id"], target["assignment_id"]
    a = canvas.assignment(cid, aid)
    before = canvas.my_submission(cid, aid)
    _preflight(a, path, now, allow_late, before)
    plan = {"course": target.get("course"), "assignment": a.get("name"), "url": target["url"],
            "due_at": kst(a.get("due_at")), "instructions": plain(a.get("description")),
            "file": str(path), "bytes": record["bytes"], "sha256": record["sha256"],
            "current": {"workflow_state": before.get("workflow_state"), "attempt": before.get("attempt"),
                        "submitted_at": kst(before.get("submitted_at"))}}
    if not new_attempt:
        same = _same_attachment(canvas, before, record)
        if same:
            return {**plan, "state": "이미 접수", "attempt": before.get("attempt"), "etl_name": same["display_name"],
                    "submitted_at": kst(before.get("submitted_at"))}
    if not yes:
        return {**plan, "state": "제출 대기", "next": "사용자가 이 과제 제출을 요청했으면 같은 명령에 --yes"}

    uploaded = canvas.upload(cid, aid, path)
    if uploaded.get("size") != record["bytes"]:
        raise EtlError(f"업로드된 크기가 다름: {uploaded.get('size')} ≠ {record['bytes']}")
    try:
        canvas.submit(cid, aid, [uploaded["id"]])
    except (EtlError, requests.RequestException) as exc:
        if isinstance(exc, LoginRequired):
            raise
        raise EtlError(f"제출 요청의 응답이 불분명함({exc}) — 다시 보내지 말고 etl.py status로 현재 시도부터 확인") from None
    after = canvas.my_submission(cid, aid)
    attached = {att["id"]: att for att in after.get("attachments") or []}
    if (after.get("workflow_state") not in DONE_STATES or uploaded["id"] not in attached
            or (after.get("attempt") or 0) <= (before.get("attempt") or 0)):
        result = {**plan, "state": "접수 미확인", "after": {k: after.get(k) for k in ("workflow_state", "attempt", "submitted_at")}}
        print(json.dumps(result, ensure_ascii=False, indent=2), file=sys.stderr)
        raise EtlError("제출 뒤 현재 시도에서 업로드한 파일을 찾지 못함 — 다시 누르지 말고 eTL 과제 화면부터 확인")
    att = attached[uploaded["id"]]
    folder = lab / "submitted" / (kst(after.get("submitted_at")) or now.isoformat())[:10]
    got = canvas.download(att["url"], folder / Path(att["display_name"]).name)
    matches = quality.digest(got) == record["sha256"]
    shot = None
    if screenshot:
        try:
            shot = folder / "etl_submitted.png"
            screenshot(target["url"], shot)
        except Exception as exc:   # 화면 캡처는 보조 기록이다. 접수 판단은 API와 재다운로드로 한다
            print(f"⚠ 접수 화면 캡처 실패: {exc}", file=sys.stderr)
            shot = None
    result = {**plan, "state": "제출 확인" if matches else "재다운로드 불일치", "attempt": after.get("attempt"),
              "submitted_at": kst(after.get("submitted_at")), "etl_name": att["display_name"], "attachment_id": att["id"],
              "downloaded": str(got), "download_matches": matches, "screenshot": str(shot) if shot else None,
              "receipt": str(folder / "receipt.json")}
    quality.save_json(folder / "receipt.json", result)
    if not matches:
        raise EtlError(f"접수된 파일이 검토본과 다름 — {got}와 {path}를 비교하고 사용자에게 알린다 (영수증 {result['receipt']})")
    return result


def status(canvas: Canvas, lab: Path | None, kind: str | None, *, assignment: str | None = None,
           download=False, today: date | None = None) -> dict:
    """현재 시도를 읽기만 한다. --download면 접수 파일을 받아 준비 기록과 대조한다."""
    target = (from_url(canvas, assignment, lab, kind) if assignment
              else find_assignment(canvas, lab, kind, today=today))
    cid, aid = target["course_id"], target["assignment_id"]
    a = canvas.assignment(cid, aid)
    sub = canvas.my_submission(cid, aid)
    out = {"course": target.get("course"), "assignment": a.get("name"), "url": target["url"],
           "due_at": kst(a.get("due_at")), "lock_at": kst(a.get("lock_at")), "instructions": plain(a.get("description")),
           "workflow_state": sub.get("workflow_state"), "attempt": sub.get("attempt"),
           "submitted_at": kst(sub.get("submitted_at")), "late": sub.get("late"),
           "attachments": [{"name": x.get("display_name"), "bytes": x.get("size")} for x in sub.get("attachments") or []]}
    if download and sub.get("attachments"):
        base = (lab.resolve() / "submitted") if lab else Path.cwd()
        folder = base / f"check-{(today or datetime.now(KST).date()).isoformat()}"
        prepared = None
        if lab and kind:
            try:
                prepared = submission.submission(lab.resolve(), kind)
            except (OSError, ValueError, KeyError):
                prepared = None
        for row, x in zip(out["attachments"], sub["attachments"]):
            got = canvas.download(x["url"], folder / Path(x["display_name"]).name)
            row.update(downloaded=str(got), sha256=quality.digest(got))
        if prepared:
            out["matches_prepared"] = any(r["sha256"] == prepared["sha256"] for r in out["attachments"])
    return out


def notices(canvas: Canvas, lab: Path | None, kind: str | None, *, assignment: str | None = None,
            days: int = 30, now: datetime | None = None) -> dict:
    """이 과목의 최근 공지(정정·재업로드)를 읽는다. 작성 전·제출 직전에 바뀐 조건이 있는지 보는 용도."""
    now = now or datetime.now(KST)
    target = (from_url(canvas, assignment, lab, kind) if assignment
              else find_assignment(canvas, lab, kind, today=now.date()))
    since = (now - timedelta(days=days)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = canvas.paged("/api/v1/announcements", **{"context_codes[]": f"course_{target['course_id']}",
                                                      "start_date": since})
    rows = [{"title": n.get("title"), "posted_at": kst(n.get("posted_at")), "text": plain(n.get("message"), 800)}
            for n in items]
    return {"course": target.get("course"), "since": kst(since), "notices": sorted(rows, key=lambda r: r["posted_at"] or "", reverse=True)}


# ───────────────────────── 브라우저 (로그인·접수 화면) ─────────────────────────
def playwright_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except ImportError:
        return False


def _launch(p, headless: bool):
    errors = []
    for channel in ("chrome", "msedge", None):
        try:
            return p.chromium.launch(channel=channel, headless=headless) if channel else p.chromium.launch(headless=headless)
        except Exception as exc:
            errors.append(f"{channel or 'chromium'}: {str(exc).splitlines()[0]}")
    raise EtlError("브라우저를 열지 못함 — " + "; ".join(errors))


def browser_login(base: str, path: Path, *, wait: int = 300, headless: bool = False) -> dict:
    """eTL 첫 화면을 열고 사용자가 로그인할 때까지 기다린 뒤 세션만 저장한다. 입력값은 읽지 않는다."""
    from playwright.sync_api import sync_playwright
    base = base.rstrip("/")
    with sync_playwright() as p:
        browser = _launch(p, headless)
        context = browser.new_context(storage_state=str(path) if path.is_file() else None, locale="ko-KR")
        page = context.new_page()
        page.goto(base + "/", wait_until="domcontentloaded")
        deadline = time.monotonic() + wait
        while True:
            r = context.request.get(base + "/api/v1/users/self", headers={"Accept": "application/json"},
                                    fail_on_status_code=False)
            if r.ok:
                user = _loads(r.text())
                break
            if time.monotonic() > deadline:
                browser.close()
                raise LoginRequired(f"{wait}초 안에 로그인이 확인되지 않음")
            page.wait_for_timeout(2000)
        path.parent.mkdir(parents=True, exist_ok=True)
        context.storage_state(path=str(path))
        browser.close()
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return {"id": user.get("id"), "name": user.get("name")}


def browser_screenshot(path: Path):
    def take(url: str, out: Path):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = _launch(p, True)
            context = browser.new_context(storage_state=str(path), viewport={"width": 1536, "height": 900}, locale="ko-KR")
            page = context.new_page()
            page.goto(url, wait_until="networkidle", timeout=60000)
            out.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(out))
            browser.close()
    return take if playwright_available() else None


# ───────────────────────── 명령 ─────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=os.environ.get("SNU_ETL_BASE", DEFAULT_BASE), help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    login = sub.add_parser("login", help="브라우저 창을 열고 사용자가 로그인할 때까지 기다린다")
    login.add_argument("--wait", type=int, default=300)
    sub.add_parser("logout", help="저장한 eTL 세션을 지운다")
    for name in ("find", "notices", "status", "submit"):
        p = sub.add_parser(name)
        p.add_argument("lab", type=Path, nargs="?", help="과제 폴더 (courses/<과목>/labNN, hwNN)")
        p.add_argument("kind", nargs="?", choices=("prelab", "report", "combined", "hw"))
        p.add_argument("--assignment", help="eTL 과제 주소 (자동으로 못 고를 때)")
        p.add_argument("--login", action="store_true", help="세션이 없으면 로그인 창을 연다")
        if name == "status":
            p.add_argument("--download", action="store_true", help="접수 파일을 받아 준비 기록과 대조")
        if name == "submit":
            p.add_argument("--yes", action="store_true", help="사용자가 제출을 요청했을 때만: 실제 업로드·제출")
            p.add_argument("--allow-late", action="store_true", help="마감 뒤 제출을 사용자가 원할 때")
            p.add_argument("--new-attempt", action="store_true", help="같은 파일이 이미 접수됐어도 새 시도를 만든다")
    args = ap.parse_args()
    state = state_path()

    def out(data, code=0):
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return code

    try:
        if args.cmd == "logout":
            existed = state.is_file()
            state.unlink(missing_ok=True)
            return out({"logout": existed, "state": str(state)})
        if args.cmd == "login":
            return out({"login": browser_login(args.base, state, wait=args.wait), "state": str(state)})
        if (args.lab is None) != (args.kind is None) or (args.lab is None and not args.assignment) \
                or (args.cmd == "submit" and args.lab is None):
            ap.error("과제 폴더와 종류를 함께 준다 (status는 --assignment만으로도 된다)")
        canvas = Canvas.from_state(args.base, state)
        try:
            canvas.me()
        except LoginRequired:
            if not args.login:
                raise
            browser_login(args.base, state)
            canvas = Canvas.from_state(args.base, state)
        if args.cmd == "find":
            return out(from_url(canvas, args.assignment, args.lab, args.kind) if args.assignment
                       else find_assignment(canvas, args.lab, args.kind))
        if args.cmd == "notices":
            return out(notices(canvas, args.lab, args.kind, assignment=args.assignment))
        if args.cmd == "status":
            return out(status(canvas, args.lab, args.kind, assignment=args.assignment, download=args.download))
        return out(submit(canvas, args.lab, args.kind, assignment=args.assignment, yes=args.yes,
                          allow_late=args.allow_late, new_attempt=args.new_attempt,
                          screenshot=browser_screenshot(state)))
    except AssignmentChoice as exc:
        return out({"error": str(exc), "candidates": exc.candidates}, 3)
    except LoginRequired as exc:
        return out({"error": str(exc)}, 4)
    except EtlError as exc:
        return out({"error": str(exc)}, 2)
    except (OSError, ValueError, KeyError) as exc:
        return out({"error": f"제출 파일 검증 실패: {exc} — submission.py prepare부터"}, 1)
    except requests.RequestException as exc:
        return out({"error": f"eTL 연결 실패: {exc}"}, 2)


if __name__ == "__main__":
    sys.exit(main())
