"""Download full texts from the national legal database (vbpl.vn) through its public API and save them as plain text.

usage: py -3 -I fetch_vbpl.py <out_dir> <ItemID> [<ItemID> ...]

Writes <out_dir>/<ItemID>.json (raw API record) and <out_dir>/<ItemID>.txt (one paragraph per line).
ItemIDs used so far: 118230 = 39/2016, 160901 = 06/2023, 162094 = 10/2023, 167991 = 12/2024.
"""
import html
import json
import os
import re
import ssl
import sys
import urllib.request

API = "https://vbpl-bientap-gateway.moj.gov.vn/api/qtdc/public/doc/"


def to_text(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", "", h)
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>", "\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", "", h))
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in t.split("\n")]
    return "\n".join(ln for ln in lines if ln)


sys.stdout.reconfigure(encoding="utf-8")
out_dir = sys.argv[1]
os.makedirs(out_dir, exist_ok=True)
ctx = ssl.create_default_context()
for item in sys.argv[2:]:
    req = urllib.request.Request(API + item, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    rec = json.load(urllib.request.urlopen(req, context=ctx, timeout=120))
    if not rec.get("success"):
        print(item, "not found:", rec.get("message"))
        continue
    d = rec["data"]
    json.dump(rec, open(os.path.join(out_dir, item + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    text = to_text((d.get("documentContent") or {}).get("content") or "")
    open(os.path.join(out_dir, item + ".txt"), "w", encoding="utf-8").write(text)
    print(item, d["docNum"], d["issueDate"][:10], "hiệu lực", (d.get("effFrom") or "")[:10], d["effStatus"]["name"], len(text.split("\n")), "dòng")
