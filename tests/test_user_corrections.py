"""사용자가 완성본을 받고 다시 고치라고 했던 것들. 같은 요청이 또 나오지 않도록 엔진이 먼저 잡는다.
가상 자료만 쓴다."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf
from docx import Document
from docx.shared import Mm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "snu-report-core/scripts"))
import bootstrap
import build
import mcode
import quality
import style_check
from proof import check_text, normalize_headings, strip_heading_labels


def kinds(warnings, prefix):
    return [w for w in warnings if w.startswith(prefix)]


class UnknownsTests(unittest.TestCase):
    """'모른다고 절대 추정된다던지 제3자인 AI가 쓴것처럼 절대 작성하지마' (2026-10-28)."""

    def test_unknowns_are_removed_not_explained(self):
        for text in ("출력이 어떻게 바뀌었는지는 알 수 없다.", "정확한 저항값은 기억나지 않는다.",
                     "당시 자료가 없어 비교하지 않았다.", "커패시터 값은 확인할 수 없으므로 생략한다."):
            notes = kinds(check_text(text), "[해명]")
            self.assertTrue(notes, text)
            self.assertIn("모르는 것은 쓰지 않는다", notes[0])

    def test_theory_statements_about_limits_pass(self):
        for text in ("두 상태는 같은 출력만으로 구별할 수 없다.", "출력만으로는 입력을 알 수 없다.",
                     "입력을 0으로 가정하면 출력은 1이다."):
            self.assertFalse(kinds(check_text(text), "[해명]"), text)


class RepeatedSentenceTests(unittest.TestCase):
    """같은 불확실성 문장이 문항마다 되풀이됐다 (2026-10-05)."""

    def test_same_sentence_in_two_answers_is_flagged(self):
        md = ("# 실험 1\n\n프로브 배율은 10배로 두었다. 출력이 입력보다 늦었다.\n\n"
              "# 실험 2\n\n프로브 배율은 10배로 두었다. 진폭이 줄었다.\n")
        self.assertTrue(kinds(style_check.check(md), "[같은 문장]"))

    def test_short_repeated_phrases_pass(self):
        md = "# 실험 1\n\n결과는 다음과 같다.\n\n# 실험 2\n\n결과는 다음과 같다.\n"
        self.assertFalse(kinds(style_check.check(md), "[같은 문장]"))


class TableValueTests(unittest.TestCase):
    """표에는 1.7066, 본문에는 1.7067 (2026-10-05)."""

    TABLE = "Table: 이론값 {#tbl:t}\n\n| 항목 | 값 (V) |\n|---|---:|\n| $V_R$ | 1.7066 |\n\n"

    def test_body_value_that_disagrees_with_table_is_flagged(self):
        warns = style_check.check(self.TABLE + "LTspice 결과는 1.7067 V로 이론과 같았다.\n")
        self.assertTrue(kinds(warns, "[값 불일치]"))

    def test_rounded_body_value_passes(self):
        warns = style_check.check(self.TABLE + "LTspice 결과는 약 1.71 V로 이론과 같았다.\n")
        self.assertFalse(kinds(warns, "[값 불일치]"))


class TypographyTests(unittest.TestCase):
    def test_ascii_hyphen_before_number_becomes_minus(self):
        """'Dly는 -' 뒤에서 줄이 바뀌었다 (2026-10-05)."""
        text = build.nbsp_text("Dly는 -41.2 μs이다. 3-bit, 2099-00000, 10-20 kHz, ![a](figs/-1.png), `x=-1`\n"
                               "| -0.5 | 1-2 |\n")
        self.assertIn("Dly는 −41.2", text)
        self.assertIn("| −0.5 | 1-2 |", text)
        for kept in ("3-bit", "2099-00000", "10-20", "figs/-1.png", "`x=-1`"):
            self.assertIn(kept, text)

    def test_guidebook_heading_variants_print_one_number(self):
        """'# 4 e)'가 번호 두 번, '# 4.C)'가 [괄호] 경고 (2026-10-23)."""
        for raw, want in (("4 e) 비교기", "비교기"), ("4.C) 회로 구성", "회로 구성"), ("5.1.A Gated RS latch", "Gated RS latch")):
            fixed, _ = normalize_headings("# " + raw + "\n")
            self.assertEqual(strip_heading_labels(fixed.strip()[2:]), want, raw)
        self.assertFalse(kinds(check_text("# 4.C) 회로 구성\n\n회로를 구성하였다.\n"), "[괄호]"))
        for kept in ("3.3V 전원", "120 nF 측정", "3-bit comparator"):
            self.assertEqual(strip_heading_labels(kept), kept)


class MatlabTests(unittest.TestCase):
    def test_figure_export_uses_valid_matlab_names(self):
        """MATLAB 변수 이름은 글자로 시작해야 한다. __h는 실행 오류 (로컬 stash, 2026-10-03)."""
        for snippet in (mcode.SAVE_FIGS, mcode.FIG_DATA):
            names = re.findall(r"(?:^|[;,]\s*|for\s+)([A-Za-z_]\w*)\s*=", snippet)
            self.assertTrue(names)
            for name in names:
                self.assertRegex(name, r"^[A-Za-z]\w*$", snippet)

    def test_pandoc_highlight_flag_matches_version(self):
        self.assertEqual(build.highlight_args("pandoc 3.11"), ["--syntax-highlighting=none"])
        self.assertEqual(build.highlight_args("pandoc.exe 3.1.9"), ["--no-highlight"])
        self.assertEqual(build.highlight_args(""), [])


def _synthetic_pdf(path: Path, fills: list[float]):
    """A4, 위아래 여백 25 mm. fills: 본문 높이 중 내용이 차지하는 비율 (쪽마다)."""
    top, bottom = Mm(25).pt, Mm(25).pt
    with pymupdf.open() as doc:
        for fill in fills:
            page = doc.new_page(width=595, height=842)
            body = 842 - top - bottom
            y, end = top + 12, top + body * fill
            while y <= end:
                page.insert_text((72, y), "본문 줄 Body line", fontsize=10)
                y += 14
            page.insert_text((290, 842 - 30), "1", fontsize=9)   # 쪽 번호는 본문으로 치지 않는다
        doc.save(path)


class LayoutTests(unittest.TestCase):
    """'페이지 너무 띄엄띄엄', '마지막 쪽에 3줄' (2026-10-07)."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.docx = self.dir / "lab01_2099-00000_Test.docx"
        doc = Document()
        for s in doc.sections:
            s.top_margin = s.bottom_margin = Mm(25)
        doc.add_paragraph("x")
        doc.save(self.docx)

    def test_loose_page_and_short_last_page_are_reported(self):
        pdf = self.dir / "a.pdf"
        _synthetic_pdf(pdf, [0.95, 0.45, 0.9, 0.05])
        warns = quality.layout_warnings(self.docx, pdf)
        self.assertEqual(len(warns), 2, warns)
        self.assertIn("2쪽", warns[0])
        self.assertIn("마지막 4쪽", warns[1])

    def test_dense_pages_pass(self):
        pdf = self.dir / "b.pdf"
        _synthetic_pdf(pdf, [0.95, 0.85, 0.4])
        self.assertEqual(quality.layout_warnings(self.docx, pdf), [])

    def test_review_needs_a_reason_to_keep_a_loose_layout(self):
        folder = quality.qa_dir(self.docx)
        folder.mkdir(parents=True)
        page = folder / "page-1.png"
        page.write_bytes(b"png")
        quality.save_json(folder / "render.json", {"docx_sha256": quality.digest(self.docx),
                          "pages": {"1": quality.digest(page)}, "pdf_sha256": None,
                          "layout": ["[배치] 1쪽 아래 45%가 비어 있음"]})
        with self.assertRaisesRegex(ValueError, "배치"):
            quality.review(self.docx, [1])
        record = quality.review(self.docx, [1], layout_ok="다음 쪽 회로도가 한 쪽 크기")
        self.assertEqual(record["layout_ok"], "다음 쪽 회로도가 한 쪽 크기")


class InstallFreshnessTests(unittest.TestCase):
    """Claude 플러그인이 10/2 버전에 머물러 있어도 --check가 '설치됨'으로 통과했다."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.old_root = bootstrap.USER_ROOT
        bootstrap.USER_ROOT = self.home
        self.addCleanup(setattr, bootstrap, "USER_ROOT", self.old_root)

    def install(self, stale: bool):
        cache = self.home / ".claude/plugins/cache/snu-ece-skills/snu-reports/0.0.1"
        for name in bootstrap.SKILL_NAMES:
            shutil.copytree(bootstrap.SKILLS_DIR / name, cache / name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.raw", "*.log", "*.db"))
        if stale:
            with (cache / "snu-report-core/SKILL.md").open("ab") as f:
                f.write(b"\nold")
        record = self.home / ".claude/plugins/installed_plugins.json"
        record.write_text(json.dumps({"version": 2, "plugins": {"snu-reports@snu-ece-skills": [
            {"scope": "user", "installPath": str(cache), "version": "0.0.1"}]}}), encoding="utf8")

    def test_stale_plugin_copy_is_not_reported_as_installed(self):
        self.install(stale=True)
        self.assertFalse(bootstrap.plugin_current())

    def test_matching_plugin_copy_is_current(self):
        self.install(stale=False)
        self.assertTrue(bootstrap.plugin_current())

    def test_crlf_checkout_of_same_commit_is_current(self):
        """Windows git은 플러그인 사본을 CRLF로 받는다. 줄바꿈만 다른 것은 같은 버전이다."""
        self.install(stale=False)
        skill = self.home / ".claude/plugins/cache/snu-ece-skills/snu-reports/0.0.1/snu-report-core/SKILL.md"
        data = skill.read_bytes()
        flipped = data.replace(b"\r\n", b"\n") if b"\r\n" in data else data.replace(b"\n", b"\r\n")
        self.assertNotEqual(flipped, data)
        skill.write_bytes(flipped)
        self.assertTrue(bootstrap.plugin_current())


if __name__ == "__main__":
    unittest.main()
