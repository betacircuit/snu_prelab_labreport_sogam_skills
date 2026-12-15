"""Synthetic text only. 보고서가 채점자에게 하는 해명·판독값 나열 때문에 AI가 쓴 글처럼 읽히는지 잡는 검사,
그리고 Claude·Codex 진입 문서가 같은 원본을 같은 방식으로 가리키는지 확인한다."""
import contextlib
import io
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "snu-report-core/scripts"))
import build  # noqa: E402
import style_check  # noqa: E402
from proof import check_text  # noqa: E402

GRADER_NOTES = (
    "CH1 파형이 CH2보다 늦게 나타나므로 CH1을 출력으로 해석하였다. 교재의 채널 지정과는 반대이다. "
    "사진으로 프로브 연결 지점을 확인할 수 없으므로 아래의 위상 부호는 이 해석을 전제로 한다.\n\n"
    "실제 배율을 알 수 없어 VAmp는 이득으로 환산하지 않았다. 방향을 섞지 않도록 한쪽 값만 썼다. "
    "세 사진은 실험 순서에 따라 각 조건에 대응시켰다.\n\n"
    "이 차이는 뒤의 표에서 함께 다룬다. 저항은 따로 측정하지 않았으므로 원인을 더 좁히지 못하였다.\n"
)
PLAIN = (
    "CH1에는 저항 양단 전압, CH2에는 입력 전압을 연결하였다.\n\n"
    "출력이 입력보다 약 40 μs 늦어 위상차는 −29°이다. 2 kHz는 공진 주파수보다 낮아 지연이 90°보다 작다.\n\n"
    "주파수를 높이자 출력 진폭이 줄고 지연이 커졌다. 인덕터의 권선 저항이 계산에서 빠진 것이 원인으로 고려된다.\n"
)
HEDGED = (
    "측정과 이론의 차이는 모두 2° 안팎이고 방향도 일정하지 않다. 소자 허용 오차와 지연 판독 오차 범위로 보인다.\n\n"
    "권선 저항이 주된 원인으로 보이며, 소자 허용 오차도 일부 영향을 주었을 것이다. 측정 잡음일 가능성이 크다.\n"
)
OBSERVED = "출력 파형에서 잘린 부분은 보이지 않았다. 두 파형은 겹쳐 보인다. 차이는 판독 오차 범위로 고려된다.\n"
LEGIT = (
    "B = 1일 때 LED가 켜지지 않았다. 두 파형은 구별할 수 없을 만큼 겹쳤다.\n\n"
    "이 결과는 hazard로 해석할 수 있다. 측정값은 이론값과 같은 경향을 보였다.\n"
)
READING_DUMP = (
    "6 kHz 화면에서는 6000.37 Hz의 주파수와 0.8417 V의 VAmp, −41.236 μs의 Dly를 읽었다. "
    "2 kHz와 비교하면 VAmp가 1.392 V에서 0.8417 V로 39.5% 줄었고 위상 지연은 31.27°에서 89.06°로 2.8배가 되었다.\n"
)
TABLE_AND_MATH = (
    "Table: 판독값 {#tbl:x}\n\n| 조건 | 주파수 (Hz) | Dly (μs) |\n|---|---:|---:|\n| 2 kHz | 2000.13 | −41.236 |\n\n"
    "$$\\phi = 360^\\circ \\times 2000.13 \\times (-41.236 \\times 10^{-6}) = -29.69^\\circ$$\n"
)


def kinds(warnings, prefix):
    return [w for w in warnings if w.startswith(prefix)]


class GraderNoteTests(unittest.TestCase):
    def test_grader_explanations_are_flagged(self):
        self.assertGreaterEqual(len(kinds(check_text(GRADER_NOTES), "[해명]")), 8)

    def test_plain_report_and_physics_interpretation_pass(self):
        self.assertFalse(kinds(check_text(PLAIN), "[해명]"))
        self.assertFalse(kinds(check_text(LEGIT), "[해명]"))
        self.assertFalse(kinds(check_text("두 상태는 같은 출력만으로 구별할 수 없다."), "[해명]"))
        self.assertFalse(kinds(check_text("입력을 0으로 가정하면 출력은 1이다."), "[해명]"))


class HedgeTests(unittest.TestCase):
    def test_hedged_error_filler_is_flagged(self):
        self.assertGreaterEqual(len(kinds(check_text(HEDGED), "[추측]")), 5)

    def test_observation_and_assertive_judgement_pass(self):
        self.assertFalse(kinds(check_text(OBSERVED), "[추측]"))
        self.assertFalse(kinds(check_text(PLAIN), "[추측]"))


class NumberDensityTests(unittest.TestCase):
    def test_reading_dump_in_prose_is_flagged(self):
        w = style_check.check(READING_DUMP)
        self.assertTrue(kinds(w, "[수치 과다]"))
        self.assertTrue(kinds(w, "[정밀도]"))

    def test_plain_report_passes(self):
        w = style_check.check(PLAIN)
        self.assertFalse(kinds(w, "[수치 과다]") + kinds(w, "[정밀도]"))

    def test_basic_comparison_verbs_may_repeat_across_answers(self):
        md = "\n\n".join(f"{f} kHz에서는 출력이 작아졌고 지연이 커졌다. 주기가 짧아 위상차가 컸다." for f in (1, 3, 5, 7))
        w = style_check.check(md)
        self.assertFalse([x for x in w if x.startswith("[어휘 반복]") and ("'크다'" in x or "'작다'" in x or "'커지다'" in x)])

    def test_tables_and_equations_keep_full_readings(self):
        w = style_check.check(TABLE_AND_MATH)
        self.assertFalse(kinds(w, "[수치 과다]") + kinds(w, "[정밀도]"))


@unittest.skipUnless(shutil.which("pandoc"), "pandoc unavailable")
class FinalGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="snu-voice-")
        ws = Path(self.temp.name)
        self.lab = ws / "courses/circuit/lab01"
        (self.lab / "report").mkdir(parents=True)
        (ws / "profile.yaml").write_text("name: Test\nstudent_id: 2099-00000\n", encoding="utf-8")
        (self.lab / "meta.yaml").write_text("lab: 1\ntitle: Synthetic RC exercise\n", encoding="utf-8")
        (self.lab / "source.txt").write_text("Synthetic assignment.", encoding="utf-8")
        req = {"scope": {"report": {"status": "confirmed", "source": "source.txt", "locator": "line 1"}},
               "items": [{"id": "(1)", "kind": "report", "status": "answered", "source": "source.txt",
                          "locator": "line 1", "answer": "RC phase", "evidence": ["source.txt"]}]}
        (self.lab / "requirements.yaml").write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def write(self, body):
        (self.lab / "report/report.md").write_text("# (1) RC phase\n\n" + body, encoding="utf-8")

    def test_final_build_stops_on_grader_notes_and_draft_still_builds(self):
        self.write(GRADER_NOTES)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(build.build(self.lab, "report", final=False).is_file())
            with self.assertRaises(SystemExit):
                build.build(self.lab, "report", final=True)

    def test_text_after_table_has_one_editable_gap_not_double_spacing(self):
        from docx import Document
        from docx.oxml.ns import qn
        self.write("Table: 판독값 {#tbl:x}\n\n| 조건 | 위상 (°) |\n|---|---:|\n| 2 kHz | −29.7 |\n\n측정 지연은 이론보다 작았다.\n")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            out = build.build(self.lab, "report", final=True)
        body = list(Document(out).element.body)
        table = next(i for i, e in enumerate(body) if e.tag == qn("w:tbl"))
        gap, after = [e for e in body[table + 1:] if e.tag == qn("w:p")][:2]
        self.assertFalse("".join(gap.itertext()).strip())
        self.assertEqual(gap.find(qn("w:pPr")).find(qn("w:pStyle")).get(qn("w:val")), "BlockSpacer")
        self.assertIn("측정 지연", "".join(after.itertext()))
        self.assertEqual(after.find(qn("w:pPr")).find(qn("w:spacing")).get(qn("w:before")), "0")

    def test_final_build_stops_on_hedged_filler(self):
        self.write(PLAIN + "\n" + HEDGED)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                build.build(self.lab, "report", final=True)

    def test_figure_spacer_does_not_lead_the_next_page(self):
        from docx import Document
        from docx.oxml.ns import qn
        from PIL import Image
        Image.new("RGB", (400, 300), "white").save(self.lab / "report/scope.png")
        self.write("![Synthetic scope](scope.png){#fig:s}\n\n출력이 입력보다 늦었다.\n")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            out = build.build(self.lab, "report", final=True)
        spacers = [p for p in Document(out).paragraphs if p.style.name == "Figure Spacer"]
        self.assertEqual(len(spacers), 1)
        self.assertEqual(spacers[0]._p.find(qn("w:pPr")).find(qn("w:keepNext")).get(qn("w:val")), "0")

    def test_final_build_passes_plain_report(self):
        self.write(PLAIN)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(build.build(self.lab, "report", final=True).is_file())


def front(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])


def runtime_steps(name: str) -> list[str]:
    text = (ROOT / "snu-report-core/references" / name).read_text(encoding="utf-8")
    return re.findall(r"(?m)^\| ([^|]+?) \|", text.split("## 호스트 도구", 1)[1])[1:]   # 머리행 '단계' 제외


class HostParityTests(unittest.TestCase):
    def test_entry_frontmatter_matches_source_skill(self):
        for host in (".agents", ".claude"):
            for slot in (ROOT / host / "skills").iterdir():
                self.assertEqual(front(slot / "SKILL.md"), front(ROOT / slot.name / "SKILL.md"), f"{host}/{slot.name}")

    def test_codex_entry_carries_the_same_ui_metadata(self):
        for source in ROOT.glob("snu-*/agents/openai.yaml"):
            entry = ROOT / ".agents/skills" / source.parents[1].name / "agents/openai.yaml"
            self.assertTrue(entry.is_file(), entry)
            self.assertEqual(entry.read_text(encoding="utf-8"), source.read_text(encoding="utf-8"))

    def test_runtime_documents_cover_the_same_steps(self):
        claude, codex = runtime_steps("runtime-claude.md"), runtime_steps("runtime-codex.md")
        self.assertTrue(claude)
        self.assertEqual(claude, codex)


if __name__ == "__main__":
    unittest.main()
