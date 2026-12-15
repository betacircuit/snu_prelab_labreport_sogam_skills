"""Synthetic course, rendering and submission fixtures. No network access."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import pymupdf
import yaml
from docx import Document

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "snu-report-core/scripts"))
import build
import ingest
import quality
import submission


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "profile.yaml").write_text("name: Test\nstudent_id: 2099-00000\n", encoding="utf8")
        self.lab = self.root / "courses/circuit/lab01"

    def make_lab(self, course="circuit"):
        self.lab = self.root / "courses" / course / ("hw01" if course == "em" else "lab01")
        self.lab.mkdir(parents=True)
        data = {"scope": {}, "items": []}
        (self.lab / "meta.yaml").write_text("hw: 1\n" if course == "em" else "lab: 1\n")
        (self.lab / "notice.txt").write_text("Synthetic assignment")
        for kind in (["hw"] if course == "em" else ["prelab", "report"]):
            source = self.lab / build.SRC[kind]
            source.parent.mkdir(exist_ok=True)
            source.write_text(f"# {kind}\n\nSynthetic answer\n")
            ref = {"source": "notice.txt", "locator": "line 1"}
            data["scope"][kind] = {**ref, "status": "confirmed"}
            data["items"].append({**ref, "id": "1", "kind": kind, "answer": kind, "status": "answered"})
        (self.lab / "requirements.yaml").write_text(yaml.safe_dump(data))
        if course == "em":
            (self.lab / "code").mkdir()
            (self.lab / "code/HW1.m").write_bytes(b"clc; clear;\n%% Problem 1\n% Fixture\nx = 1;\n")
        return data

    def deliver(self, kind, final=True, pages=1):
        values = build.load_vars(self.lab, kind)
        path = self.lab / "build" / (build.submission_stem(kind, values) + ".docx")
        path.parent.mkdir(exist_ok=True)
        doc = Document()
        doc.add_paragraph(kind)
        doc.save(path)
        quality.record_build(path, self.lab, kind, build.TEMPLATES / "style.yaml", final=final)
        folder = quality.qa_dir(path)
        pdf = folder / (path.stem + ".pdf")
        images = {}
        with pymupdf.open() as doc:
            for n in range(1, pages + 1):
                page = doc.new_page()
                page.insert_text((30, 50), f"{kind} {n}")
                doc.xref_set_key(page.xref, "Group", "<</Type/Group/S/Transparency/CS/DeviceRGB>>")
                png = folder / f"page-{n}.png"
                page.get_pixmap().save(png)
                images[str(n)] = quality.digest(png)
            doc.save(pdf)
        quality.save_json(folder / "render.json", {"docx_sha256": quality.digest(path),
                          "pages": images, "pdf_sha256": quality.digest(pdf)})
        quality.review(path, list(range(1, pages + 1)))
        with contextlib.redirect_stdout(io.StringIO()):
            return quality.deliver(path, self.lab, kind)

    def test_combined_order_and_changed_file(self):
        self.make_lab()
        prelab = self.deliver("prelab", pages=2)
        report = self.deliver("report")
        result = submission.submission(self.lab, "combined", prepare=True)
        path = Path(result["file"])
        self.assertEqual(result["pages"], 3)
        with pymupdf.open(path) as pdf:
            self.assertEqual([p.get_text().strip() for p in pdf], ["prelab 1", "prelab 2", "report 1"])
            for page in pdf:
                self.assertEqual(pdf.xref_get_key(page.xref, "Group/CS"), ("name", "/DeviceRGB"))
        self.assertTrue(prelab.exists() and report.exists())
        self.assertEqual(submission.submission(self.lab, "combined"), result)
        path.write_bytes(report.with_suffix(".pdf").read_bytes())
        with self.assertRaises(ValueError):
            submission.submission(self.lab, "combined")

    def test_logic_separate_download_and_changed_assignment(self):
        self.make_lab("logic")
        path = self.deliver("prelab").with_suffix(".pdf")
        with self.assertRaises(ValueError):
            submission.submission(self.lab, "combined", prepare=True)
        with self.assertRaises(ValueError):
            submission.submission(self.lab, "prelab")
        info = submission.submission(self.lab, "prelab", prepare=True)
        self.assertEqual(info["file"], str(path))
        downloaded = self.root / "retrieved.pdf"
        downloaded.write_bytes(path.read_bytes())
        self.assertTrue(submission.submission(self.lab, "prelab", downloaded=downloaded)["download_matches"])
        for invalid in (path, self.root / "profile.yaml"):
            with self.assertRaises(ValueError):
                submission.submission(self.lab, "prelab", downloaded=invalid)
        (self.lab / "notice.txt").write_text("Correction")
        with self.assertRaises(ValueError):
            submission.submission(self.lab, "prelab")

    def test_draft_cannot_be_delivered_after_review(self):
        self.make_lab()
        with self.assertRaisesRegex(ValueError, "final"):
            self.deliver("report", final=False)

    def test_modified_source_pdf_cannot_be_repackaged(self):
        self.make_lab()
        path = self.deliver("prelab").with_suffix(".pdf")
        self.deliver("report")
        path.write_bytes(path.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            submission.submission(self.lab, "combined", prepare=True)

    def test_updated_measurement_log_invalidates_delivery(self):
        self.make_lab("logic")
        self.deliver("report")
        submission.submission(self.lab, "report", prepare=True)
        (self.lab / "report/evidence.yaml").write_text("reading: 42\n")
        with self.assertRaises(ValueError):
            submission.submission(self.lab, "report")

    def test_video_is_classified_as_measurement_evidence(self):
        lab, sub, name, _ = ingest.classify(Path("Lab03_test_2.mp4"), "03")
        self.assertEqual((lab, sub, name), ("03", "report/videos", "Lab03_test_2.mp4"))

    def test_hw_zip_stale_code_nested_entries_and_extras(self):
        self.make_lab("em")
        target = self.deliver("hw")
        archive = target.with_suffix(".zip")
        info = submission.submission(self.lab, "hw", prepare=True)
        self.assertEqual(info["file"], str(archive))
        self.assertEqual(submission.submission(self.lab, "hw"), info)
        code = self.lab / "code/HW1.m"
        original = code.read_bytes()
        code.write_bytes(original + b"% changed")
        with self.assertRaises(ValueError):
            submission.submission(self.lab, "hw")
        code.write_bytes(original)
        for name, data, extra in [("HW1.m", b"x" * len(original), False),
                                  ("folder/HW1.m", original, False), ("HW1.m", original, True)]:
            with self.subTest(name=name, extra=extra):
                with ZipFile(archive, "w") as z:
                    z.write(target.with_suffix(".pdf"), target.stem + ".pdf")
                    z.writestr(name, data)
                    if extra:
                        z.writestr("backup.m", original)
                with self.assertRaises(ValueError):
                    submission.submission(self.lab, "hw", prepare=True)

    def test_image_must_be_in_answer_section(self):
        data = self.make_lab()
        relative = "report/figs/a.png"
        (self.lab / "report/figs").mkdir()
        (self.lab / relative).write_bytes(b"fixture")
        data["items"][1]["required_images"] = [relative]
        (self.lab / "requirements.yaml").write_text(yaml.safe_dump(data))
        image = "![Measurement](figs/a.png){#fig:scope}"
        header = "# report\n\n"
        for content in ["", "# other\n" + image, "<!--\n" + image + "\n-->", "~~~\n" + image + "\n~~~"]:
            self.assertTrue(quality.check_requirements(self.lab, "report", header + content))
        self.assertEqual(quality.check_requirements(self.lab, "report", header + "## detail\n" + image), [])

    def test_inspect_existing_hw4_without_profile_or_build_records(self):
        folder = self.root / "external"
        folder.mkdir()
        archive = folder / "HW4_Test_2099-00000.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("HW4.m", "x = 4;")
            with pymupdf.open() as pdf:
                pdf.new_page()
                z.writestr(archive.stem + ".pdf", pdf.tobytes())
        downloaded = folder / "renamed.zip"
        downloaded.write_bytes(archive.read_bytes())
        before = {p: quality.digest(p) for p in folder.iterdir()}
        result = submission.inspect_existing(archive, downloaded)
        self.assertTrue(result["download_matches"])
        self.assertIn("HW4.m", result["sources"])
        self.assertEqual(before, {p: quality.digest(p) for p in folder.iterdir()})
        with self.assertRaises(ValueError):
            submission.inspect_existing(archive, archive)

    def test_ingest_preserves_same_day_skeleton_revisions(self):
        self.make_lab("em")
        source = self.root / "HW_1.m"
        with contextlib.redirect_stdout(io.StringIO()):
            for n in (1, 2, 3, 4, 4):
                source.write_text(f"x = {n};")
                ingest.process(self.root, "em", [source], False, None, False)
        versions = [p.read_text() for p in (self.lab / "code").glob("HW_1*.m")]
        self.assertCountEqual(versions, [f"x = {n};" for n in range(1, 5)])
        self.assertEqual(source.read_text(), "x = 4;")

    def test_missing_duplicate_is_restored_from_new_copy(self):
        self.make_lab("em")
        inbox = self.root / "inbox/em"
        inbox.mkdir(parents=True)
        path = inbox / "HW1_skeleton.m"
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(2):
                path.write_text("x = 1;")
                ingest.process(self.root, "em", [path], True, None, False)
                saved = self.lab / "code" / path.name
                self.assertEqual(saved.read_text(), "x = 1;")
                saved.unlink()


if __name__ == "__main__":
    unittest.main()
