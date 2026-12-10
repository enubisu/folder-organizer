#!/usr/bin/env python3
"""Folder Organiser - public web version.

Run locally:
    python3 app.py

The app accepts files in the browser, sorts them by extension, and returns
one ZIP file. Uploaded file contents are processed in memory and are not
saved to the server's disk.
"""
import base64
import io
import json
import os
import re
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import PurePosixPath

PORT = int(os.environ.get("PORT", "8765"))
MAX_TOTAL_BYTES = 20 * 1024 * 1024  # 20 MB total per request
MAX_FILES = 30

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


def category_for(name):
    suffix = PurePosixPath(name).suffix.lower()
    for category, extensions in CATEGORIES.items():
        if suffix in extensions:
            return category
    return "Other"


def safe_filename(name):
    # Remove folder paths and characters that can cause confusing filenames.
    name = str(name).replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f]", "", name).strip()
    if name in {"", ".", ".."}:
        return "unnamed_file"
    return name[:180]


def unique_zip_name(category, filename, used):
    stem, suffix = os.path.splitext(filename)
    candidate = f"{category}/{filename}"
    number = 1
    while candidate.casefold() in used:
        candidate = f"{category}/{stem} ({number}){suffix}"
        number += 1
    used.add(candidate.casefold())
    return candidate


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Folder Organiser</title>
<style>
:root{--bg:#d4a49a;--fg:#8c4f4a}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#1c1c1c;
font-family:"Avenir Next Condensed","Arial Narrow",Arial,sans-serif;font-weight:700;text-transform:uppercase;padding:24px}
.card{position:relative;width:min(520px,100%);min-height:440px;background:var(--bg);color:var(--fg);padding:28px 30px}
h1{margin:0 0 24px;font-size:30px;text-shadow:2px 2px 4px rgba(0,0,0,.18)}
.box{min-height:135px;border:3px solid var(--fg);display:flex;align-items:center;justify-content:center;
gap:22px;font-size:21px;cursor:pointer;padding:20px;text-align:center}
.box.drag{background:rgba(0,0,0,.08)}
.box svg{width:46px;height:46px;stroke:var(--fg);fill:none;stroke-width:4;stroke-linecap:round;stroke-linejoin:round;flex-shrink:0}
button{font:inherit;text-transform:uppercase;border:0;background:var(--fg);color:var(--bg);padding:13px 20px;
cursor:pointer;font-size:16px;width:100%;margin-top:18px}
button:disabled{opacity:.55;cursor:not-allowed}
#st{font-size:13px;line-height:1.5;margin-top:16px;min-height:20px;overflow-wrap:anywhere}
#files{font-size:12px;line-height:1.5;margin-top:10px;max-height:90px;overflow:auto}
.note{font-size:10px;line-height:1.5;margin-top:18px;max-width:390px}
.col{position:absolute;right:20px;top:20px;font-size:11px;cursor:pointer}
.col input{width:20px;height:20px;border:0;padding:0;background:none;vertical-align:middle;cursor:pointer}
@media(max-width:480px){.card{padding:24px 18px}.col{position:static;display:block;margin-bottom:16px}}
</style>
</head>
<body>
<main class="card">
<label class="col">COLOUR <input type="color" id="cp" value="#d4a49a"></label>
<h1>Folder Organiser</h1>
<div class="box" id="box" role="button" tabindex="0">
<span>Upload files</span>
<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M24 30V8M14 18l10-10 10 10M6 30v10h36V30"/></svg>
</div>
<input type="file" id="fi" multiple hidden>
<div id="files">NO FILES SELECTED</div>
<button id="go" disabled>Organise &amp; Download ZIP</button>
<div id="st" aria-live="polite">SELECT FILES TO GET STARTED.</div>
<div class="note">FILES ARE SORTED BY FILE TYPE. MAXIMUM 30 FILES AND 20 MB PER ZIP. FILES ARE PROCESSED IN MEMORY AND ARE NOT SAVED TO THE SERVER.</div>
</main>
<script>
const $=id=>document.getElementById(id);
let selected=[];
function shade(h,f){const n=[1,3,5].map(i=>Math.round(parseInt(h.substr(i,2),16)*f));
return "#"+n.map(v=>v.toString(16).padStart(2,"0")).join("")}
function theme(c){document.documentElement.style.setProperty("--bg",c);
document.documentElement.style.setProperty("--fg",shade(c,.55));$("cp").value=c;try{localStorage.setItem("folder-organiser-colour",c)}catch(e){}}
let saved="#d4a49a";try{saved=localStorage.getItem("folder-organiser-colour")||saved}catch(e){}
theme(saved);
$("cp").oninput=e=>theme(e.target.value);
function setFiles(files){
 selected=Array.from(files||[]);
 $("files").textContent=selected.length?selected.map(f=>f.name).join(" · "):"NO FILES SELECTED";
 $("go").disabled=selected.length===0;
 $("st").textContent=selected.length?"READY TO ORGANISE.":"SELECT FILES TO GET STARTED.";
}
$("box").onclick=()=>$("fi").click();
$("box").onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();$("fi").click()}};
$("fi").onchange=e=>setFiles(e.target.files);
$("box").ondragover=e=>{e.preventDefault();$("box").classList.add("drag")};
$("box").ondragleave=()=>$("box").classList.remove("drag");
$("box").ondrop=e=>{e.preventDefault();$("box").classList.remove("drag");setFiles(e.dataTransfer.files)};
function toBase64(file){return new Promise((resolve,reject)=>{
 const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);
 reader.onerror=reject;reader.readAsDataURL(file);
})}
$("go").onclick=async()=>{
 if(!selected.length)return;
 const total=selected.reduce((n,f)=>n+f.size,0);
 if(selected.length>30){$("st").textContent="PLEASE SELECT 30 FILES OR FEWER.";return}
 if(total>20*1024*1024){$("st").textContent="TOTAL FILE SIZE MUST BE 20 MB OR LESS.";return}
 $("go").disabled=true;$("st").textContent="ORGANISING FILES...";
 try{
  const files=[];
  for(const f of selected)files.push({name:f.name,data:await toBase64(f)});
  const response=await fetch("/organise",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({files})});
  if(!response.ok){const msg=await response.text();throw new Error(msg||"The server could not organise these files.")}
  const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download="organised_files.zip";document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
  $("st").textContent="DONE! YOUR ZIP FILE HAS BEEN DOWNLOADED.";
 }catch(err){$("st").textContent="ERROR: "+err.message}
 finally{$("go").disabled=selected.length===0}
};
</script>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def send_bytes(self, status, body, content_type="text/plain; charset=utf-8", extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in {"/", "/index.html"}:
            self.send_bytes(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/health":
            self.send_bytes(200, b"ok")
        else:
            self.send_bytes(404, b"Not found")

    def do_POST(self):
        if self.path != "/organise":
            self.send_bytes(404, b"Not found")
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_TOTAL_BYTES * 2:
                self.send_bytes(413, b"Request is too large or empty.")
                return

            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
            files = payload.get("files", [])
            if not isinstance(files, list) or not files or len(files) > MAX_FILES:
                self.send_bytes(400, b"Please upload between 1 and 30 files.")
                return

            total_bytes = 0
            decoded = []
            for item in files:
                if not isinstance(item, dict):
                    raise ValueError("Invalid file data.")
                name = safe_filename(item.get("name", "unnamed_file"))
                encoded = item.get("data", "")
                if not isinstance(encoded, str):
                    raise ValueError("Invalid file data.")
                data = base64.b64decode(encoded, validate=True)
                total_bytes += len(data)
                if total_bytes > MAX_TOTAL_BYTES:
                    self.send_bytes(413, b"Total file size must be 20 MB or less.")
                    return
                decoded.append((name, data))

            output = io.BytesIO()
            used = set()
            with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, data in decoded:
                    category = category_for(name)
                    archive_name = unique_zip_name(category, name, used)
                    archive.writestr(archive_name, data)

            self.send_bytes(
                200,
                output.getvalue(),
                "application/zip",
                {"Content-Disposition": 'attachment; filename="organised_files.zip"'},
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
            self.send_bytes(400, b"Could not read the uploaded files. Please try again.")
        except Exception:
            self.send_bytes(500, b"Something went wrong while organising the files.")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Folder Organiser is running on port {PORT}")
    server.serve_forever()
