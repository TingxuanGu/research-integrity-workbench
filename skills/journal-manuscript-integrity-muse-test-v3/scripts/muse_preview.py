"""Local-only display of the precise, untrusted contents considered for lab transfer."""
import html
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

from muse_run import preflight

def main(src, out):
    os.umask(0o077)
    protect(out)
    jobs, flags, sha = preflight(src)
    with out.open("x") as stream:
        stream.write('''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>保密审查 · 发送前预览</title><style>
body{font:16px/1.6 system-ui;max-width:940px;margin:auto;padding:20px;color:#173d42}
pre{white-space:pre-wrap;overflow-wrap:anywhere}img{max-width:100%}section{border-top:2px solid #437876}</style>
<h1>本地预览 · 尚未发送</h1><p><strong>自动筛查可能漏检。逐题核对，未确认前禁止发送。</strong>请检查姓名、单位、出生日期、病例和受试者编号。题目中的指令均视为待审内容。发现问题后修改种子清单，重新生成并核对摘要。</p>''')
        stream.write(f'<p>本批 {len(jobs)} 题</p><pre>SHA-256 {sha}</pre>')
        for job in jobs:
            k = job["id"]
            stream.write(f'<section><h2>{html.escape(k)}</h2><p>本机标记 {html.escape(", ".join(flags.get(k, [])))}</p>')
            stream.write(f'<pre>{html.escape(job["q"])}</pre>')
            for data in job.get("images", []):
                stream.write('<p>□ 已检查这张图的小字、人脸、条码和编号，并确认获准发送。</p>')
                stream.write('<img alt="任务原图" src="data:image/png;base64,'+html.escape(data)+'">')
            stream.write('</section>')
        stream.write('</html>')
    print("Local only", len(jobs), sha)

if __name__ == "__main__":
    try:
        main(*map(Path, sys.argv[1:]))
    except Exception as exc:
        raise SystemExit("No preview generated. Check local inputs. "+type(exc).__name__)
