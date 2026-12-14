import os
import re
import secrets
import socket
import unicodedata
from flask import Flask, request, send_from_directory, abort, render_template_string
from markupsafe import escape

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SHARED_DIR = os.path.join(BASE_DIR, "shared")
os.makedirs(SHARED_DIR, exist_ok=True)

TOKEN = secrets.token_urlsafe(16)
PORT = 5000

app = Flask(__name__)

PAGE = """
<!doctype html>
<title>Phone Computer Transfer</title>
<h1>Send a file to this computer</h1>
<form method="post" action="/upload?token={{ token }}" enctype="multipart/form-data">
  <input type="file" name="file" required>
  <button type="submit">Send</button>
</form>
<h1>Files on this computer</h1>
<ul>
{% for f in files %}
  <li><a href="/download/{{ f|urlencode }}?token={{ token }}">{{ f }}</a></li>
{% else %}
  <li>No files yet.</li>
{% endfor %}
</ul>
"""


# Characters Windows won't allow in a file name, plus control characters.
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
# Names Windows reserves for devices, with or without an extension.
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}
MAX_NAME_BYTES = 200


def safe_filename(raw):
    """Clean an uploaded file name but keep non-Latin letters (Arabic, Chinese, emoji...).

    Returns "" when nothing usable is left.
    """
    name = unicodedata.normalize("NFC", raw)
    # Browsers may send a full path; keep only the last part.
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = _BAD_CHARS.sub("_", name)
    name = name.strip(" .")
    if not name:
        return ""
    # Windows also reserves "CON.txt", "nul.tar.gz" and so on.
    if name.split(".")[0].rstrip(" ").upper() in _RESERVED:
        name = "_" + name
    stem, ext = os.path.splitext(name)
    # Keep the name short enough for every filesystem, without cutting a character in half.
    while len((stem + ext).encode("utf-8")) > MAX_NAME_BYTES and stem:
        stem = stem[:-1].rstrip(" .")
    return (stem + ext) if stem else ""


def save_unique(f, name):
    """Save f in SHARED_DIR as name, or "name (1).ext", "name (2).ext"... if taken.

    Uses exclusive create so two uploads at once can't claim the same name.
    """
    stem, ext = os.path.splitext(name)
    n = 0
    while True:
        candidate = name if n == 0 else f"{stem} ({n}){ext}"
        try:
            with open(os.path.join(SHARED_DIR, candidate), "xb") as out:
                f.save(out)
            return candidate
        except FileExistsError:
            n += 1


def check_token():
    if request.args.get("token") != TOKEN:
        abort(403)


@app.route("/")
def index():
    check_token()
    files = sorted(os.listdir(SHARED_DIR))
    return render_template_string(PAGE, token=TOKEN, files=files)


@app.route("/upload", methods=["POST"])
def upload():
    check_token()
    f = request.files.get("file")
    if f is None or f.filename == "":
        return "No file selected.", 400
    name = safe_filename(f.filename)
    if not name:
        return "Invalid file name.", 400
    name = save_unique(f, name)
    return f"Saved {escape(name)}. <a href='/?token={TOKEN}'>Back</a>"


@app.route("/download/<path:name>")
def download(name):
    check_token()
    return send_from_directory(SHARED_DIR, name, as_attachment=True)


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # no data is sent; this just reveals the network address
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    print(f"Open this on your phone: http://{local_ip()}:{PORT}/?token={TOKEN}")
    app.run(host="0.0.0.0", port=PORT)