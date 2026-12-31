"""Generate two synthetic tasks locally without sending requests or reading a manuscript."""
import base64
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_run import digest, preflight, probe_image, write


def generate(folder):
    os.umask(0o077)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "regions").mkdir()
    picture = probe_image("63791")
    data = base64.b64decode(picture)
    img = "regions/Check-1.png"
    (folder / img).write_bytes(data)
    jobs = [
        dict(id="Check", q="核对统计表中的五位数字是否与图注一致。\n图像1 [P1] 编号。\nL1 图注 63792。", images=[picture]),
        dict(id="Basic", q="请比较下面两行的颜色名称是否相同。\nL1 蓝色\nL2 蓝色"),
    ]
    trace = {j["id"]: dict(q=j["q"], images=[]) for j in jobs}
    trace["Check"]["images"] = [dict(file=img, sha=digest(data), source="P1")]
    write(folder / "packets.json", jobs)
    write(folder / "review.json", trace)
    return preflight(folder)[2]


if __name__ == "__main__":
    print("Synthetic tasks only. No network.", generate(Path(sys.argv[1])))
