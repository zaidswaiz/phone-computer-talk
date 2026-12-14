import os
import secrets
import socket
from flask import Flask, request, send_from_directory, abort, render_template_string
from werkzeug.utils import secure_filename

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
  <li><a href="/download/{{ f }}?token={{ token }}">{{ f }}</a></li>
{% else %}
  <li>No files yet.</li>
{% endfor %}
</ul>
"""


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
    name = secure_filename(f.filename)
    if not name:
        return "Invalid file name.", 400
    f.save(os.path.join(SHARED_DIR, name))
    return f"Saved {name}. <a href='/?token={TOKEN}'>Back</a>"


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