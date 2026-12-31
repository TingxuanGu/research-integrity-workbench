"""Private two-stage BF16 review. Check locally unless run is explicitly selected."""
import argparse
import base64
import hashlib
import html
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from muse_guard import protect

from muse_collect import inspect, parse
from muse_pack import IdentifierFound, check
from muse_sources import verify
from muse_prompt import SYSTEM

MODEL = "muse-glimmer-1.5:30b-gguf-bf16"
DIGEST = "f768d50e1b7aac766d3e24d18ed785e0ab74a9938c1305cc002bd62dc4c5040c"
LIMIT = {"low": 2350, "high": 10240}
FLAGS = {"numeric", "conflict", "complex", "critical"}
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=7",
       "-o", "ControlPath=none", "-o", "ServerAliveInterval=15"]
def target():
    """Both values come from the local operator, never from an evidence packet."""
    alias = os.environ.get("MUSE_SSH_ALIAS", "")
    hostname = os.environ.get("MUSE_EXPECTED_HOST", "")
    for value in (alias, hostname):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", value):
            raise ValueError("Set a trusted SSH alias and expected hostname")
    return alias, hostname



def ensure(test):
    if not test:
        raise ValueError("Private review check failed")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)


def read(path):
    return json.loads(path.read_text())


def screen_image(data):
    """OCR is local and supplementary. Never log recognized content."""
    languages = subprocess.run(
        ["tesseract", "--list-langs"], capture_output=True, check=True, timeout=15,
        text=True).stdout.split()
    if "eng" not in languages:
        raise ValueError("Tesseract English data required")
    lang = "eng+chi_sim" if "chi_sim" in languages else "eng"
    out = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", lang, "--psm", "11"],
        input=data, capture_output=True, check=True, timeout=90,
        env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    check(" ".join(out.stdout.decode().split()))


def preflight(source):
    """No model access. Reject unexpected fields before anything can leave the Mac."""
    raw = (source / "packets.json").read_bytes()
    trace, jobs = inspect(source)
    ensure(json.loads(raw) == jobs and 1 <= len(jobs) <= 64)
    for j in jobs:
        ensure(set(j) in ({"id", "q"}, {"id", "q", "images"}))
        ensure(re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,47}", j["id"]))
        check(j["id"])
        ensure(isinstance(j["q"], str) and 0 < len(j["q"].strip()) <= 35000)
        check(j["q"])
        if "images" in j:
            ensure(isinstance(j["images"], list) and 1 <= len(j["images"]) <= 4)
        for raw_image in j.get("images", []):
            data = base64.b64decode(raw_image, validate=True)
            ensure(len(data) <= 4000000 and data.endswith(b"IEND\xaeB\x60\x82"))
            with Image.open(io.BytesIO(data)) as im:
                ensure(im.format == "PNG" and max(im.size) <= 1800 and not im.info and im.n_frames == 1)
                im.verify()
            screen_image(data)
    if (source / "sources.json").exists():
        verify(source, expected_packet=digest(raw))
    elif jobs != demo_jobs():
        raise ValueError("Source binding required. Rebuild the batch.")
    flags = read(source / "flags.json") if (source / "flags.json").exists() else {}
    ensure(isinstance(flags, dict) and set(flags) <= set(trace))
    for tags in flags.values():
        ensure(isinstance(tags, list) and set(tags) <= FLAGS)
    return jobs, flags, digest(raw)


def triggers(job, answer, flags):
    """Use task purpose, not the manuscript body. A generic caveat is not enough."""
    reasons = list(flags.get(job["id"], []))
    focus = job["q"].splitlines()[0]
    if re.search(r"置信区间|风险比|P\s*值|显著性|回归表|统计表|\b(?:cox|HR|(?-i:OR)|CI|p[- ]?value|hazard ratio|odds ratios?|confidence intervals?)\b", focus, re.I):
        reasons.append("statistics")
    if re.search(r"总数|合计|分母|百分比复算|重新计算|recalculate|denominator", focus, re.I):
        reasons.append("arithmetic")
    if re.search(r"共享样本|队列重叠|病例重叠|点位数|曲线重合|阶梯线|overlapping cohorts|\b(?:curves?|kaplan[- ]meier|paired samples?|sample (?:matching|overlap)|point counts?)\b", focus, re.I):
        reasons.append("visual-check")
    if answer is None:
        reasons.append("incomplete")
    else:
        if len(answer["issues"]) >= 6 or len(answer["uncertain"]) >= 6:
            reasons.append("list-limit")
        if any(re.search(r"未全部列|仅列前|其余.*未列|受.*上限|读数冲突|无法区分.*曲线|数字.*看不清|cannot distinguish.*curves?|illegible digits", u, re.I)
               for u in answer["uncertain"]):
            reasons.append("unresolved")
    return sorted(set(reasons))


def probe_image(digits="58247"):
    im = Image.new("RGB", (440, 146), "white")
    font = ImageFont.load_default(size=86)
    ImageDraw.Draw(im).text((68, 12), digits, font=font, fill="black")
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def demo_jobs():
    picture = probe_image("63791")
    jobs = [
        dict(id="Check", q="核对统计表中的五位数字是否与图注一致。\n图像1 [P1] 编号。\nL1 图注 63792。", images=[picture]),
        dict(id="Basic", q="请比较下面两行的颜色名称是否相同。\nL1 蓝色\nL2 蓝色"),
    ]
    return jobs


def server_command(level, destination):
    """Only local operator settings may select a device or server executable."""
    index = os.environ.get("MUSE_GPU_INDEX", "0")
    binary = os.environ.get("MUSE_OLLAMA_BIN", "/snap/ollama/current/bin/ollama")
    models = os.environ.get("MUSE_MODELS_DIR", "/var/snap/ollama/common/models")
    if not re.fullmatch(r"[0-9]{1,3}", index):
        raise ValueError("MUSE_GPU_INDEX must be a nonnegative integer")
    for path in (binary, models):
        if not re.fullmatch(r"/[a-zA-Z0-9._/+ -]+", path) or ".." in Path(path).parts:
            raise ValueError("Use absolute server paths without traversal")
    alias, hostname = destination
    worker = (HERE / "muse_worker.py").read_text()
    return SSH + [alias, shlex.join(["python3", "-I", "-S", "-u", "-c", worker, index,
                                     "3", "16", binary, models, level, "f16", hostname])]


def remote(level, jobs, log, destination):
    """Only send in-memory vetted fields, after verified model and synthetic probe."""
    cmd = server_command(level, destination)
    visual = any(j.get("images") for j in jobs)
    state = "init"
    with log.open("x") as f, subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=subprocess.DEVNULL, text=True) as proc:
        for line in proc.stdout:
            item = json.loads(line)
            event = item["event"]
            f.write(line)
            f.flush()
            if event == "unavailable":
                raise ValueError("Server unavailable. Run muse_doctor.py --server")
            if event == "tag":
                ensure(state == "init" and item["model"] == MODEL and item["precision"] == "BF16"
                       and item["digest"].split(":")[-1] == DIGEST)
                state = "tag"
            elif event == "loaded":
                ensure(state == "tag" and item["tag"].split(":")[-1] == DIGEST and
                       item["slots"] == ["3", "16384"] and item["vision"] == ["CUDA0"]
                       and item["layers"][-2:] == ["53/53", "6/6"])
                state = "loaded"
            elif event == "ready":
                ensure(state == "loaded" and item["level"] == level)
                proc.stdin.write(json.dumps(probe_image() if visual else "") + "\n")
                proc.stdin.flush()
                state = "ready"
            elif event == "checked":
                ensure(state == "ready" and item["level"] == level and item["visual"] == visual)
                payload = dict(sys=SYSTEM, jobs=[dict(j, level=level) for j in jobs])
                proc.stdin.write(json.dumps(payload) + "\n")
                proc.stdin.close()
                state = "sent"
            elif event in {"error", "safety-stop", "thermal-stop"}:
                state = "halted"
            elif event == "stopped":
                ensure(state == "sent")
                state = "stopped"
        ensure(proc.wait() == 0 and state == "stopped")


def collect(jobs, level, records):
    expected = {j["id"]: len(j.get("images", [])) for j in jobs}
    answers, failed, seen = {}, {}, set()
    for row in records:
        if row["event"] not in ("answer", "failed"):
            continue
        k = row["id"]
        ensure(k in expected and k not in seen)
        seen.add(k)
        if row["event"] == "failed":
            failed[k] = "transport"
            continue
        ensure(row["model"] == MODEL and row["level"] == level and row["cap"] == LIMIT[level])
        try:
            item = parse(row, expected[k])
            ensure(set(item) == {"read", "issues", "uncertain"} and any(x.strip() for x in item["read"]))
            answers[k] = item
        except (TypeError, ValueError, KeyError):
            failed[k] = "length" if row.get("reason") == "length" else "invalid"
    ensure(seen == set(expected))
    return answers, failed


def stage(out, level, jobs, destination):
    if not jobs:
        return {}, {}
    file = out / (level + ".jsonl")
    started = time.monotonic()
    remote(level, jobs, file, destination)
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    ans, failed = collect(jobs, level, rows)
    write(out / (level + ".json"), dict(answers=ans, failed=failed, wall=time.monotonic()-started,
                                        sha256=digest(file.read_bytes())))
    print(level, "completed", len(ans), "of", len(jobs), flush=True)
    # Infrastructure failures are not evidence for a second model pass.
    ensure("transport" not in failed.values())
    return ans, failed


def route(jobs, answers, flags):
    why = {j["id"]: triggers(j, answers.get(j["id"]), flags) for j in jobs}
    return {k: v for k, v in why.items() if v}


def report(out, jobs, why, low, high):
    h = html.escape
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>保密初审与复审</title>
<style>body{max-width:1100px;margin:auto;padding:24px;color:#163c42;background:#f3f6f5;font:16px/1.65 system-ui}
section{margin:16px 0;background:white;border-radius:12px;padding:18px}img{max-width:100%;max-height:380px}
summary{cursor:pointer;color:#147363}div{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr))}
article{overflow-wrap:anywhere;background:#f6f8fa;padding:14px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<h1>保密投稿前审查 · BF16</h1><p>仅供本地人工核对。模型意见可能漏项或误读。两档有分歧时回看原件与独立复算，无自动放行。</p>''']
    pending = []
    parts.append(f"<p>Low 完成 {len(low)}/{len(jobs)}　High 完成 {len(high)}/{len(why)}</p>")
    for j in jobs:
        k = j["id"]
        if k not in low or (k in why and k not in high):
            pending.append(k)
        parts.append(f'<section><h2>{h(k)} · {h("、".join(why.get(k, ["仅初审"])))}</h2>')
        if k in pending:
            parts.append("<b>有未完成环节，请人工补查。</b>")
        parts.append("<details><summary>查看原始任务和局部图像</summary><pre>"+h(j["q"])+"</pre>")
        for image in j.get("images", []):
            parts.append('<img alt="局部图" src="data:image/png;base64,'+h(image)+'">')
        parts.append("</details><div>")
        for label, a in [("Low 初审", low), ("High 独立复审", high)]:
            if a is high and k not in why:
                continue
            parts.append("<article><strong>"+label+"</strong>")
            if k not in a:
                parts.append("<p>未完成</p>")
            else:
                for field, title in [("read","直接读取"),("issues","待核对"),("uncertain","不确定")]:
                    parts.append("<h4>"+title+"</h4><ul>"+("".join("<li>"+h(u)+"</li>" for u in a[k][field]) or "<li>无记录</li>")+"</ul>")
            parts.append("</article>")
        parts.append("</div></section>")
    parts.append("</html>")
    with (out / "index.html").open("x") as f:
        f.write("\n".join(parts))
    write(out / "summary.json", dict(status="MANUAL_REVIEW", low_ok=len(low), total=len(jobs),
                                     high_ok=len(high), selected=len(why), incomplete=pending))
    return pending


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["check", "run"])
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--approved-lab-sha256")
    p.add_argument("--reviewed-deidentified", action="store_true",
                   help="Confirm manual review of every text and image for this approved batch")
    args = p.parse_args()
    jobs, flags, sha = preflight(args.source)
    if args.action == "check":
        print("Offline preflight only", len(jobs), "SHA256", sha)
        return
    if not args.reviewed_deidentified:
        p.error("Confirm de-identification of every previewed item before sending")
    ensure(args.approved_lab_sha256 == sha and args.out is not None)
    destination = target()
    out = args.out
    protect(out, directory=True)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(out / "manifest.json", dict(version="0.4.0", model=MODEL, digest=DIGEST, caps=LIMIT,
          reviewed_deidentified=True, input_sha=sha, flags=flags, time=time.time(), python=sys.version,
          scripts={f.name:digest(f.read_bytes()) for f in HERE.glob("*.py")}))
    low, _ = stage(out, "low", jobs, destination)
    why = route(jobs, low, flags)
    write(out / "route.json", why)
    review = [j for j in jobs if j["id"] in why]
    high, _ = stage(out, "high", review, destination)
    missing = report(out, jobs, why, low, high)
    print("MANUAL_REVIEW", len(missing), "incomplete")
    if missing:
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except IdentifierFound:
        raise SystemExit("Possible identifier in text or image. Redact locally and rebuild.")
    except Exception as exc:
        print("Stopped. Check private inputs and run muse_doctor.py for prerequisites.", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
