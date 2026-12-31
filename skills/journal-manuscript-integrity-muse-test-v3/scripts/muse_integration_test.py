"""Offline regression tests with generated documents. No SSH or model is used."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import muse_doctor
import muse_run as runner
from muse_guard import protect
from muse_pack import check
from muse_sources import verify


class PrivateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        mask = os.umask(0o077)
        self.addCleanup(os.umask, mask)

    def invoke(self, name, *args, fails=False):
        env = dict(os.environ)
        for key in ("PAPER_FRAUD_AUDITOR_ROOT", "MUSE_EXPECTED_HOST", "MUSE_SSH_ALIAS"):
            env.pop(key, None)
        result = subprocess.run([sys.executable, "-IB", HERE / ("muse_" + name + ".py"), *args],
                                cwd=self.folder, capture_output=True, text=True, env=env,
                                timeout=120, umask=0o022)
        if fails:
            self.assertNotEqual(result.returncode, 0, name)
        else:
            self.assertEqual(result.returncode, 0, result.stderr[-500:])
        return result

    def test_offline_workflow_and_source_versions(self):
        root = self.folder
        label = runner.probe_image("63791")
        from base64 import b64decode
        image = io.BytesIO(b64decode(label))
        pdf = root / "a.pdf"
        Image.open(image).save(pdf)
        other = root / "b.pdf"
        Image.new("RGB", (440, 146), "white").save(other)
        for key, para in [
            ("cn", "为了验证中文文档在不同运行环境下能否完整提取，我们使用完全虚构的例子检查系统对中文标点和中文段落的处理。"),
            ("en", "This paragraph contains only synthetic statements to test document extraction. "),
        ]:
            doc = Document()
            if key == "en":
                doc.add_paragraph("Synthetic label 63792.")
            for _ in range(20):
                doc.add_paragraph(para)
            doc.add_picture(image)
            doc.save(root / (key + ".docx"))
            self.invoke("prepare", root / (key + ".docx"), pdf, root / key)
            self.assertIn(para, (root / key / "numbered.txt").read_text())
        doc = root / "en.docx"
        text = root / "en/numbered.txt"
        plan = root / "bound/plan.json"
        batch = root / "batch"
        seed = [dict(id="FigA", focus="Compare labels.", lines=[1],
                     regions=[["P1", [0, 0, 599, 198], "label"]])]
        (root / "seed.json").write_text(json.dumps(seed))
        (root / "groups.json").write_text(json.dumps({"FigA": ["L1", "P1@label"]}))
        self.invoke("join", root / "seed.json", root / "groups.json", plan.parent)
        for d, f in [(doc, other), (root / "cn.docx", pdf)]:
            self.invoke("panels", d, f, text, plan, batch, fails=True)
            self.assertFalse(batch.exists())
        self.invoke("panels", doc, pdf, text, plan, batch)
        self.assertEqual(stat.S_IMODE(batch.stat().st_mode), 0o700)
        for path in batch.rglob("*"):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600)
        self.invoke("inventory", root / "cn", batch, root / "wrong.json", fails=True)
        self.invoke("inventory", root / "en", batch, root / "inventory.json")
        sources = json.loads((root / "inventory.json").read_text())["sources"]
        self.assertEqual(sources, verify(batch))
        self.invoke("run", "check", batch)
        self.invoke("preview", batch, root / "preview.html")
        self.assertIn("63792", (root / "preview.html").read_text())
        with Image.open(batch / "regions/FigA-1.png") as im:
            box = [0, 0, *im.size]
        config = root / "metrics-plan.json"
        config.write_text(json.dumps(dict(ocr=[dict(name="number", file="FigA-1.png", box=box)])))
        self.invoke("metrics", pdf, text, batch / "regions", config, root / "metrics.json")
        self.assertEqual(json.loads((root / "metrics.json").read_text())["ocr"]["number"], 63791)
        self.invoke("metrics", other, text, batch / "regions", config, root / "wrong.json", fails=True)
        for path in (pdf, doc, text, plan, batch / "review.json"):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                runner.preflight(batch)
            path.write_bytes(original)
        (batch / "sources.json").unlink()
        with self.assertRaises(ValueError):
            runner.preflight(batch)

    def test_identifier_filters_and_ocr(self):
        for value in ("作者：虚构甲，单位：虚构大学", "受试者编号 SYNTHETIC",
                      "Date of birth: synthetic", "Full name: Example Person",
                      "Patient ID: SYNTHETIC", "住院号 SYNTHETIC", "synthetic@example.org"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                check(value)
        image = Image.new("RGB", (700, 100), "white")
        ImageDraw.Draw(image).text((25, 12), "Patient ID: SYNTHETIC",
                                   font=ImageFont.load_default(size=48), fill="black")
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        with self.assertRaises(ValueError):
            runner.screen_image(buf.getvalue())

    def test_manual_confirmation(self):
        batch = self.folder / "input"
        self.invoke("demo", batch)
        sha = runner.digest((batch / "packets.json").read_bytes())
        args = ["run", str(batch), "--out", str(self.folder / "output"), "--approved-lab-sha256", sha]
        with patch.object(runner, "target", side_effect=AssertionError("target selected")), \
                patch.object(sys, "argv", ["muse_run.py", *args]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            runner.main()
        self.assertFalse((self.folder / "output").exists())

    def test_two_stages_with_simulated_answers(self):
        batch = self.folder / "input"
        self.invoke("demo", batch)
        out = self.folder / "output"
        sha = runner.digest((batch / "packets.json").read_bytes())
        args = ["muse_run.py", "run", str(batch), "--out", str(out),
                "--approved-lab-sha256", sha, "--reviewed-deidentified"]
        calls = {}

        def simulate(level, jobs, log, destination):
            calls[level] = jobs
            with log.open("x") as stream:
                for job in jobs:
                    result = dict(read=["synthetic"], issues=[], uncertain=[])
                    row = dict(event="answer", id=job["id"], level=level, model=runner.MODEL,
                               cap=runner.LIMIT[level], reason="stop", images=len(job.get("images", [])),
                               text=json.dumps(result))
                    stream.write(json.dumps(row) + "\n")

        env = dict(MUSE_SSH_ALIAS="test-alias", MUSE_EXPECTED_HOST="example.invalid")
        with patch.object(sys, "argv", args), patch.dict(os.environ, env), \
                patch.object(runner, "remote", simulate), contextlib.redirect_stdout(io.StringIO()):
            runner.main()
        self.assertEqual(calls["low"], runner.demo_jobs())
        self.assertEqual(calls["high"], calls["low"][:1])
        self.assertEqual(runner.read(out / "summary.json")["incomplete"], [])
        manifest = (out / "manifest.json").read_text()
        for value in env.values():
            self.assertNotIn(value, manifest)

    def test_private_paths(self):
        root = self.folder
        shared = root / "shared"
        shared.mkdir()
        shared.chmod(0o755)
        with self.assertRaises(ValueError):
            protect(shared / "low.json")
        (root / ".git").mkdir()
        with self.assertRaises(ValueError):
            protect(root / "results", directory=True)

    def test_english_review(self):
        def route(focus):
            return runner.triggers({"id": "Test", "q": focus}, dict(issues=[], uncertain=[]), {})
        self.assertEqual(route("Are these red or blue?"), [])
        self.assertIn("statistics", route("Report OR and its limits"))
        self.assertIn("statistics", route("Compare odds ratios"))
        self.assertIn("visual-check", route("How many survival curves are distinguishable?"))
        self.assertIn("visual-check", route("Check paired samples"))
        self.assertIn("visual-check", route("比较阶梯线数量"))

    def test_missing_programs(self):
        with patch.dict(os.environ, {"PATH": str(self.folder)}):
            errors = muse_doctor.local()
        for name in ("pdftotext", "tesseract"):
            self.assertIn("Missing " + name, errors)

    def test_device_profiles_without_ssh(self):
        # Run the worker's read-only diagnostic with simulated device data.
        config = dict(MUSE_GPU_INDEX="2", MUSE_OLLAMA_BIN=sys.executable,
                      MUSE_MODELS_DIR=str(self.folder))
        with patch.dict(os.environ, config):
            args = shlex.split(runner.server_command("doctor", ("example.invalid", os.uname().nodename))[-1])
        self.assertEqual(args[6], "2")
        self.assertEqual(args[9:11], [sys.executable, str(self.folder)])
        def probe(gib, busy=0):
            replies = [f"GPU-test, Synthetic, {gib * 1024}, test", f"{busy}, 80000, 42, 8, 0"]
            with patch.object(sys, "argv", ["worker", *args[6:]]), \
                    patch("subprocess.check_output", side_effect=replies), \
                    patch.object(sys, "platform", "linux"), patch("os.access", return_value=True), \
                    patch("urllib.request.build_opener") as opener, \
                    patch("signal.signal"), contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaises(SystemExit) as result:
                opener.return_value.open.return_value.__enter__.return_value.read.return_value = '{"models":[]}'
                runpy.run_path(str(HERE / "muse_worker.py"))
            return result.exception.code
        for gib in (72, 80, 96):
            self.assertEqual(probe(gib), 0)
        self.assertNotEqual(probe(48), 0)
        self.assertNotEqual(probe(80, 1024), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
