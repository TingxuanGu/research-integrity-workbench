"""Generate two synthetic tasks locally without sending requests or reading a manuscript."""
import base64
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

from muse_run import demo_jobs, digest, preflight, probe_image, write


def generate(folder):
    os.umask(0o077)
    protect(folder, directory=True)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "regions").mkdir()
    picture = probe_image("63791")
    data = base64.b64decode(picture)
    img = "regions/Check-1.png"
    (folder / img).write_bytes(data)
    jobs = demo_jobs()
    trace = {j["id"]: dict(q=j["q"], images=[]) for j in jobs}
    trace["Check"]["images"] = [dict(file=img, sha=digest(data), source="P1")]
    write(folder / "packets.json", jobs)
    write(folder / "review.json", trace)
    return preflight(folder)[2]


if __name__ == "__main__":
    print("Synthetic tasks only. No network.", generate(Path(sys.argv[1])))
