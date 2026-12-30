import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SHARED_DIR", str(tmp_path))
    server.app.config["TESTING"] = True
    with server.app.test_client() as c:
        yield c


def upload(client, filename, data=b"hello"):
    return client.post(
        f"/upload?token={server.TOKEN}",
        data={"file": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
    )


def test_same_name_gets_numbered_instead_of_overwriting(client, tmp_path):
    for i in range(3):
        assert upload(client, "photo.jpg", f"v{i}".encode()).status_code == 200
    assert sorted(os.listdir(tmp_path)) == ["photo (1).jpg", "photo (2).jpg", "photo.jpg"]
    assert (tmp_path / "photo.jpg").read_bytes() == b"v0"
    assert (tmp_path / "photo (2).jpg").read_bytes() == b"v2"


@pytest.mark.parametrize("name", ["صورة.jpg", "照片.png", "café 🎉.heic"])
def test_unicode_names_are_kept(client, tmp_path, name):
    assert upload(client, name).status_code == 200
    assert os.listdir(tmp_path) == [name]


def test_unicode_name_round_trips_through_download(client):
    upload(client, "صورة.jpg", b"pic")
    page = client.get(f"/?token={server.TOKEN}").get_data(as_text=True)
    assert "صورة.jpg" in page
    r = client.get(f"/download/صورة.jpg?token={server.TOKEN}")
    assert r.status_code == 200 and r.data == b"pic"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("../../evil.txt", "evil.txt"),
        ("C:\\Users\\me\\file.txt", "file.txt"),
        ('a<b>c:d"e|f?g*.txt', "a_b_c_d_e_f_g_.txt"),
        ("CON.txt", "_CON.txt"),
        ("nul.tar.gz", "_nul.tar.gz"),
        ("  name. ", "name"),
        ("...", ""),
        ("e\u0301.txt", "\u00e9.txt"),  # decomposed accent is normalised
    ],
)
def test_safe_filename(raw, expected):
    assert server.safe_filename(raw) == expected


def test_long_names_are_trimmed_without_breaking_characters():
    name = server.safe_filename("字" * 300 + ".jpg")
    assert name.endswith(".jpg")
    assert len(name.encode("utf-8")) <= server.MAX_NAME_BYTES
    name.encode("utf-8").decode("utf-8")


def test_unusable_name_is_rejected(client, tmp_path):
    assert upload(client, "..").status_code == 400
    assert os.listdir(tmp_path) == []


def test_saved_message_escapes_html(client):
    body = upload(client, "x&y.txt").get_data(as_text=True)
    assert "x&amp;y.txt" in body


def test_download_link_works_for_names_with_hash(client):
    upload(client, "notes #1.txt", b"n")
    page = client.get(f"/?token={server.TOKEN}").get_data(as_text=True)
    assert "/download/notes%20%231.txt?token=" in page
    r = client.get(f"/download/notes%20%231.txt?token={server.TOKEN}")
    assert r.status_code == 200 and r.data == b"n"
