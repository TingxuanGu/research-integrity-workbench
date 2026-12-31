"""Offline regression suite. No access to real documents or network."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import muse_run as m


def reject(call):
    try:
        call()
    except (ValueError, FileExistsError, SystemExit):
        return
    raise AssertionError("operation should stop")


def run():
    with patch.dict(m.os.environ, {}, clear=True):
        reject(m.target)
        m.os.environ.update(MUSE_SSH_ALIAS="lab-test", MUSE_EXPECTED_HOST="node.invalid")
        assert m.target()==("lab-test", "node.invalid")
        m.os.environ.update(MUSE_SSH_ALIAS="-oFlag")
        reject(m.target)
    sample = dict(read=["甲"], issues=[], uncertain=["缺少原始记录"])
    jobs = [dict(id="First", q="比较图例。"), dict(id="Second", q="统计表核验。")]
    answers = {j["id"]: sample for j in jobs}
    assert m.route(jobs, answers, {}) == {"Second": ["statistics"]}
    assert m.route(jobs[:1], answers, {}) == {}
    assert m.route(jobs[:1], answers, {"First":["conflict"]}) == {"First":["conflict"]}
    assert m.route(jobs[:1], {}, {}) == {"First":["incomplete"]}
    assert m.triggers(jobs[0], dict(sample, issues=["x"]*6), {}) == ["list-limit"]
    row = dict(event="answer", level="low", cap=2350, images=0, model=m.MODEL, id="First",
               reason="stop", text=json.dumps(sample))
    def parse(x):
        return m.collect(jobs[:1], "low", [x])
    assert parse(row)[0]["First"] == sample
    assert parse(dict(row, reason="length"))[1]["First"] == "length"
    assert parse(dict(row, text="{}"))[1]["First"] == "invalid"
    assert parse(dict(row, text=json.dumps(dict(sample, read=[]))))[1]["First"] == "invalid"
    for bad in (dict(row,model="q4"),dict(row,level="high"),dict(row,id="other")):
        reject(lambda:parse(bad))
    reject(lambda:m.collect(jobs[:1], "low", [row,row]))
    with tempfile.TemporaryDirectory() as td:
        src = Path(td)
        def pack(x):
            (src/"packets.json").write_text(json.dumps([x]))
            (src/"review.json").write_text(json.dumps({x["id"]:dict(q=x["q"],images=[])}))
            return m.preflight(src)
        for q in ("病案号 A", "患者姓名 A", "person@example.org", "https://invalid.test", "MRN 9"):
            reject(lambda:m.check(q))
        reject(lambda:pack(dict(jobs[0],metadata="x")))
        m.check(jobs[0]["q"])
        reject(lambda:pack(jobs[0]))
        from muse_demo import generate
        src = src / "example"
        generate(src)
        td = str(src)
        with patch.object(m, "remote", side_effect=AssertionError("transport opened")):
            with contextlib.redirect_stdout(io.StringIO()), patch.object(sys,"argv",["m","check",td]):
                m.main()
            with patch.object(sys,"argv",["m","run",td,"--out",td+"/output","--reviewed-deidentified","--approved-lab-sha256","wrong"]):
                reject(m.main)
            with patch.dict(m.os.environ, {'MUSE_SSH_ALIAS':'','MUSE_EXPECTED_HOST':''}), patch.object(sys,"argv",[
                "m","run",td,"--out",td+"/output","--reviewed-deidentified","--approved-lab-sha256",
                m.digest((src/"packets.json").read_bytes())]):
                reject(m.main)
        assert not (src/"output").exists()
        assert m.report(src,jobs,{"Second":["statistics"]},answers,{}) == ["Second"]
        reject(lambda:m.report(src,jobs,{},answers,{}))
        assert m.read(src/"summary.json")["status"]=="MANUAL_REVIEW"
        assert "default-src 'none'" in (src/"index.html").read_text()
    print("Offline privacy and routing checks passed")


if __name__=="__main__":
    run()
