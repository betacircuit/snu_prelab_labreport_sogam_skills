#!/usr/bin/env python3
"""검토한 제출 파일을 준비하고 첨부 직전 또는 eTL 재다운로드 후 대조한다.

  python submission.py prepare courses/logic/lab03 prelab
  python submission.py prepare courses/circuit/lab03 combined
  python submission.py check courses/em/hw03 hw [--downloaded <접수 파일>]
  python submission.py inspect <기존 PDF 또는 ZIP> [--downloaded <접수 파일>]

로컬 검사만 한다. 사이트 접속, 파일 전송, 접수 확인은 호스트의 별도 단계다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

import pymupdf

import quality
from build import HW_FILENAME_RE, load_vars, submission_stem
from ws import find_workspace


KINDS = {"logic": ("prelab", "report"), "circuit": ("prelab", "report", "combined"), "em": ("hw",)}


def reviewed_pdf(lab: Path, kind: str) -> tuple[Path, str, int]:
    values = load_vars(lab, kind)
    if values["key"] != lab.parent.name or lab.name != ("hw" if kind == "hw" else "lab") + values["lab"]:
        raise ValueError("과목 또는 과제 번호가 폴더와 다름")
    docx = lab / "build" / (submission_stem(kind, values) + ".docx")
    target, _, rendered, _ = quality.verified_target(docx, lab, kind)
    receipt = json.loads((quality.qa_dir(docx) / "delivery.json").read_text(encoding="utf-8"))
    if Path(receipt["delivered"]) != target or receipt["sha256"] != quality.digest(target) or receipt["sha256"] != rendered["docx_sha256"]:
        raise ValueError("전달 DOCX가 달라짐 — 수정본을 다시 검토하고 deliver 실행")
    pdf = target.with_suffix(".pdf")
    if not rendered.get("pdf_sha256") or quality.digest(pdf) != rendered["pdf_sha256"]:
        raise ValueError("검토한 PDF와 전달본이 다르거나 PDF가 없음")
    with pymupdf.open(pdf) as document:
        if not document.is_pdf or document.needs_pass or not document.page_count or document.page_count != len(rendered["pages"]):
            raise ValueError("PDF를 읽을 수 없거나 검토한 쪽 수와 다름")
        return pdf, rendered["pdf_sha256"], document.page_count


def combine(pdfs: list[Path], target: Path):
    """Publish only after comparing every merged page to its reviewed source in order."""
    with TemporaryDirectory(dir=target.parent) as folder:
        tmp = Path(folder) / target.name
        with pymupdf.open() as merged:
            for path in pdfs:
                with pymupdf.open(path) as source:
                    start = merged.page_count
                    merged.insert_pdf(source)
                    # Word adds a page transparency group. insert_pdf can drop it,
                    # changing anti-aliasing. Never reuse source object references.
                    for page in source:
                        group_type, group = source.xref_get_key(page.xref, "Group")
                        if group_type == "dict" and not re.search(r"\d+\s+\d+\s+R\b", group):
                            merged.xref_set_key(merged[start + page.number].xref, "Group", group)
            merged.save(tmp)
        with pymupdf.open(tmp) as result:
            i = 0
            for path in pdfs:
                with pymupdf.open(path) as source:
                    for page in source:
                        if (i >= result.page_count or page.rect != result[i].rect
                                or page.get_text() != result[i].get_text()
                                or page.get_pixmap(dpi=150).digest != result[i].get_pixmap(dpi=150).digest):
                            raise ValueError(f"통합 PDF {i + 1}쪽이 검토본과 다름")
                        i += 1
            if i != result.page_count:
                raise ValueError("통합 PDF에 여분의 쪽이 있음")
        tmp.replace(target)


def zip_contents(archive: Path) -> dict:
    """Check exact names, multiplicity and CRC without extracting untrusted paths."""
    if not HW_FILENAME_RE.fullmatch(archive.stem):
        raise ValueError("ZIP 이름은 HW번호_이름_학번.zip 형식이어야 함")
    expected = [archive.stem + ".pdf", archive.stem.split("_")[0] + ".m"]
    contents = {}
    with ZipFile(archive) as z:
        if sorted(z.namelist()) != sorted(expected):
            raise ValueError("ZIP 최상위에 " + ", ".join(expected) + " 두 파일만 있어야 함")
        for name in expected:
            if not z.getinfo(name).file_size:
                raise ValueError("ZIP 안에 빈 파일이 있음: " + name)
            sha = hashlib.sha256()
            with z.open(name) as stream:
                header = stream.read(1024)
                if name.endswith(".pdf") and b"%PDF-" not in header:
                    raise ValueError("ZIP 안의 PDF 형식 오류")
                sha.update(header)
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    sha.update(chunk)
            contents[name] = sha.hexdigest()
    return contents


def compare_download(record: dict, downloaded: Path | None):
    if downloaded:
        if downloaded.samefile(record["file"]) or quality.digest(downloaded) != record["sha256"]:
            raise ValueError("별도 다운로드 파일이 아니거나 준비한 파일과 내용이 다름")
        record["download_matches"] = True
    return record


def inspect_existing(path: Path, downloaded: Path | None = None) -> dict:
    """Read-only comparison for an existing file, never a delivery authorization."""
    path = path.resolve()
    record = {"file": str(path), "bytes": path.stat().st_size, "sha256": quality.digest(path),
              "scope": "파일 구조와 해시만 확인. 문항·코드 내용과 접수 상태는 별도 확인"}
    if path.suffix.lower() == ".zip":
        record["sources"] = zip_contents(path)
    elif path.suffix.lower() == ".pdf":
        with pymupdf.open(path) as doc:
            if not doc.is_pdf or doc.needs_pass or not doc.page_count:
                raise ValueError("읽을 수 있는 PDF가 아님")
            record["pages"] = doc.page_count
    else:
        raise ValueError("기존 PDF 또는 기전연 ZIP을 지정한다")
    return compare_download(record, downloaded)


def submission(lab: Path, kind: str, *, prepare=False, downloaded: Path | None = None) -> dict:
    lab = lab.resolve()
    course = lab.parent.name
    root = find_workspace(lab)
    if not root or lab.parent.parent != root / "courses" or kind not in KINDS.get(course, ()):
        raise ValueError("작업 폴더 또는 과목과 제출 종류가 맞지 않음")
    if prepare and downloaded:
        raise ValueError("재다운로드 대조는 check에서만 가능")
    parts = ("prelab", "report") if kind == "combined" else (kind,)
    sources = [reviewed_pdf(lab, part) for part in parts]
    target = sources[-1][0]
    inputs = {p.name: sha for p, sha, _ in sources}
    if kind == "combined":
        target = target.with_name(target.stem + "_예비및실험보고서.pdf")
        if prepare:
            combine([p for p, _, _ in sources], target)
    elif kind == "hw":
        code = lab / "code" / f"HW{int(lab.name[2:])}.m"
        inputs[code.name] = quality.digest(code)
        if quality.digest(target.parent / code.name) != inputs[code.name]:
            raise ValueError("전달한 MATLAB 코드가 변경됨")
        target = target.with_suffix(".zip")
        if zip_contents(target) != inputs:
            raise ValueError("ZIP의 코드 또는 PDF가 검토본과 다름")
    manifest = lab / "build" / "qa" / f"submission-{kind}.json"
    record = {"course": course, "unit": lab.name, "kind": kind, "file": str(target),
              "bytes": target.stat().st_size, "sha256": quality.digest(target),
              "pages": sum(count for _, _, count in sources), "sources": inputs}
    if prepare:
        quality.save_json(manifest, record)
    elif not manifest.is_file() or json.loads(manifest.read_text(encoding="utf-8")) != record:
        raise ValueError("준비 기록이 없거나 파일이 달라짐 — 제출은 중지하고 확인 전용이면 inspect로 대조")
    return compare_download(record, downloaded)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("prepare", "check", "inspect"))
    parser.add_argument("path", type=Path, help="과제 폴더, inspect는 기존 PDF 또는 ZIP 경로")
    parser.add_argument("kind", nargs="?", choices=("prelab", "report", "combined", "hw"))
    parser.add_argument("--downloaded", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "inspect":
            if args.kind:
                parser.error("inspect는 파일 경로만 지정한다")
            output = inspect_existing(args.path, args.downloaded)
        else:
            if not args.kind:
                parser.error("prepare와 check에는 제출 종류가 필요하다")
            output = submission(args.path, args.kind, prepare=args.action == "prepare", downloaded=args.downloaded)
    except (OSError, ValueError, KeyError, RuntimeError, BadZipFile) as exc:
        print(f"제출 파일 검증 실패: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
