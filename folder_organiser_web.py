#!/usr/bin/env python3
"""Folder Organiser (browser version). No installs needed.

Run:  python3 folder_organiser_web.py
It opens in your browser. Keep Terminal open while using it (Ctrl+C to quit).
"""
import json
import shutil
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

PORT = 8765
DOWNLOADS = Path.home() / "Downloads"
SETTLE_SECONDS = 5
SKIP_EXT = {".crdownload", ".part", ".download", ".tmp", ".opdownload"}
CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".svg", ".bmp", ".tiff"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".rtf", ".pages", ".md", ".odt"},
    "Spreadsheets": {".xls", ".xlsx", ".csv", ".numbers"},
    "Presentations": {".ppt", ".pptx", ".key"},
    "Videos": {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"},
    "Audio": {".mp3", ".wav", ".m4a", ".flac", ".aac", ".aiff"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".tgz"},
    "Installers": {".dmg", ".pkg", ".iso"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".sh", ".java", ".c", ".cpp", ".swift"},
}
state = {"on": False, "total": 0}


def category_for(name):
    ext = Path(name).suffix.lower()
    for cat, exts in CATEGORIES.items():
        if ext in exts:
            return cat
    return "Other"


def unique(folder, name):
    t, n = folder / name, 1
    while t.exists():
        t = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
        n += 1
    return t


def sort_downloads():
    now = time.time()
    for p in DOWNLOADS.iterdir():
        if (not p.is_file() or p.name.startswith(".")
                or p.suffix.lower() in SKIP_EXT
                or now - p.stat().st_mtime < SETTLE_SECONDS):
            continue
        try:
            folder = DOWNLOADS / category_for(p.name)
            folder.mkdir(exist_ok=True)
            shutil.move(str(p), str(unique(folder, p.name)))
            state["total"] += 1
        except Exception:
            pass


def worker():
    while True:
        if state["on"] and DOWNLOADS.exists():
            sort_downloads()
        time.sleep(4)


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Folder Organiser</title>
<style>
:root{--bg:#d4a49a;--fg:#8c4f4a}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#1c1c1c;
font-family:"Avenir Next Condensed","Arial Narrow",sans-serif;font-weight:700;text-transform:uppercase}
.card{position:relative;width:480px;height:340px;background:var(--bg);color:var(--fg);padding:22px 30px;zoom:1.6}
h1{margin:0;font-size:28px;text-shadow:2px 2px 4px rgba(0,0,0,.25)}
.toggle{position:absolute;left:122px;top:70px;width:224px;height:40px;border:3px solid var(--fg);
border-radius:20px;cursor:pointer}
.knob{position:absolute;top:3px;left:3px;width:28px;height:28px;border-radius:50%;background:var(--fg);transition:left .2s}
.on .knob{left:187px}
.lab{position:absolute;top:116px;font-size:18px}
.box{position:absolute;left:84px;top:156px;width:302px;height:82px;border:3px solid var(--fg);
display:flex;align-items:center;justify-content:center;gap:34px;font-size:20px;cursor:pointer}
.box.drag{background:rgba(0,0,0,.08)}
.box svg{width:44px;height:44px;stroke:var(--fg);fill:none;stroke-width:5;stroke-linecap:round;stroke-linejoin:round}
.cap{position:absolute;left:84px;top:254px;font-size:12px;line-height:1.3}
#st{position:absolute;left:84px;top:300px;font-size:13px}
.col{position:absolute;right:20px;bottom:14px;font-size:13px;cursor:pointer}
.col input{width:22px;height:22px;border:0;padding:0;background:none;vertical-align:middle;cursor:pointer}
</style></head><body>
<div class="card">
<h1>Folder Organiser</h1>
<div class="toggle" id="tg"><div class="knob"></div></div>
<span class="lab" style="left:122px">Off</span><span class="lab" style="left:322px">On</span>
<div class="box" id="box"><span>Upload files</span>
<svg viewBox="0 0 48 48"><path d="M24 30V8M14 18l10-10 10 10M6 30v10h36V30"/></svg></div>
<input type="file" id="fi" multiple hidden>
<div class="cap">When uploaded they will sort the documents<br>into the respected folders.</div>
<div id="st"></div>
<label class="col">Colour <input type="color" id="cp" value="#d4a49a"></label>
</div>
<script>
const $=id=>document.getElementById(id), st=$("st");
function shade(h,f){const n=[1,3,5].map(i=>Math.round(parseInt(h.substr(i,2),16)*f));
return "#"+n.map(v=>v.toString(16).padStart(2,"0")).join("")}
function theme(c){document.documentElement.style.setProperty("--bg",c);
document.documentElement.style.setProperty("--fg",shade(c,.55));$("cp").value=c;localStorage.col=c}
theme(localStorage.col||"#d4a49a");
$("cp").oninput=e=>theme(e.target.value);
function show(s){$("tg").classList.toggle("on",s.on);
st.textContent=s.on?"Auto-sorting downloads... ("+s.total+" sorted)":(s.total?s.total+" sorted":"Paused")}
$("tg").onclick=async()=>show(await (await fetch("/toggle",{method:"POST"})).json());
async function poll(){try{show(await (await fetch("/state")).json())}catch(e){}}
setInterval(poll,2000);poll();
async function up(files){let n=0;for(const f of files){
await fetch("/upload",{method:"POST",headers:{"X-Filename":encodeURIComponent(f.name)},body:f});n++}
st.textContent="Sorted "+n+" file(s) into folders";}
$("box").onclick=()=>$("fi").click();
$("fi").onchange=e=>{up(e.target.files);e.target.value=""};
$("box").ondragover=e=>{e.preventDefault();$("box").classList.add("drag")};
$("box").ondragleave=()=>$("box").classList.remove("drag");
$("box").ondrop=e=>{e.preventDefault();$("box").classList.remove("drag");up(e.dataTransfer.files)};
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/state":
            self.send(json.dumps(state))
        else:
            self.send(PAGE, "text/html; charset=utf-8")

    def do_POST(self):
        if self.path == "/toggle":
            state["on"] = not state["on"]
            self.send(json.dumps(state))
        elif self.path == "/upload":
            name = Path(unquote(self.headers.get("X-Filename", "file"))).name
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            folder = DOWNLOADS / category_for(name)
            folder.mkdir(parents=True, exist_ok=True)
            unique(folder, name).write_bytes(data)
            state["total"] += 1
            self.send(json.dumps(state))


if __name__ == "__main__":
    threading.Thread(target=worker, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"Folder Organiser running at http://127.0.0.1:{PORT}  (Ctrl+C to quit)")
    webbrowser.open(f"http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
