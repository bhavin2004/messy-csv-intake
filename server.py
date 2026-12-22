#!/usr/bin/env python3
"""Tiny web demo for Messy CSV Intake: paste CSV, get cleaned CSV + report."""
import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer
from cleaner import clean_csv
import tempfile, pathlib

PAGE = """<!doctype html><title>Messy CSV Intake</title>
<h1>Messy CSV Intake</h1><p>Paste messy CSV, get cleaned output + validation report.</p>
<textarea id=t rows=12 cols=90></textarea><br><button onclick=go()>Clean</button>
<pre id=o></pre><script>
async function go(){let r=await fetch('/api/clean',{method:'POST',body:document.getElementById('t').value});
document.getElementById('o').textContent=JSON.stringify(await r.json(),null,2)}
</script>"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.encode() if self.path == "/" else b'{"status":"ok"}'
        ct = "text/html" if self.path == "/" else "application/json"
        self.send_response(200); self.send_header("Content-Type", ct); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        text = self.rfile.read(n).decode("utf-8", "replace")
        try:
            with tempfile.TemporaryDirectory() as td:
                inp, outp = pathlib.Path(td)/"in.csv", pathlib.Path(td)/"out.csv"
                inp.write_text(text)
                report = clean_csv(inp, outp, dedupe_keys=["email"] if "email" in text.splitlines()[0].lower() else None)
                cleaned = outp.read_text()
            out = {"cleaned_csv": cleaned, "report": report}
        except Exception as e:
            out = {"error": str(e)}
        body = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8000"))), H).serve_forever()
