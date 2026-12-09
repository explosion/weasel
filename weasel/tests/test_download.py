import gzip
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx2
import pytest

from weasel.cli.assets import fetch_asset
from weasel.util import download_file

CONTENT = b"some asset content\n" * 1000
GZIPPED = gzip.compress(CONTENT)


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/asset.txt":
            self._send(200, CONTENT)
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/asset.txt")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/encoded.txt.gz":
            # A server that labels a gzip file with Content-Encoding: the
            # download must keep the bytes exactly as served.
            self._send(200, GZIPPED, {"Content-Encoding": "gzip"})
        elif self.path == "/truncated":
            self.send_response(200)
            self.send_header("Content-Length", str(len(CONTENT)))
            self.end_headers()
            self.wfile.write(CONTENT[:100])
            self.wfile.flush()
            self.close_connection = True
        else:
            self._send(404, b"not found")

    def _send(self, status, body, headers=None):
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def server_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_download_file_http(server_url, tmp_path):
    dest = tmp_path / "asset.txt"
    download_file(f"{server_url}/asset.txt", dest)
    assert dest.read_bytes() == CONTENT
    assert list(tmp_path.iterdir()) == [dest]


def test_download_file_http_follows_redirects(server_url, tmp_path):
    dest = tmp_path / "asset.txt"
    download_file(f"{server_url}/redirect", dest)
    assert dest.read_bytes() == CONTENT


def test_download_file_http_keeps_raw_bytes(server_url, tmp_path):
    dest = tmp_path / "encoded.txt.gz"
    download_file(f"{server_url}/encoded.txt.gz", dest)
    assert dest.read_bytes() == GZIPPED


def test_download_file_http_skips_existing(server_url, tmp_path):
    dest = tmp_path / "asset.txt"
    dest.write_bytes(b"existing")
    download_file(f"{server_url}/asset.txt", dest)
    assert dest.read_bytes() == b"existing"
    download_file(f"{server_url}/asset.txt", dest, force=True)
    assert dest.read_bytes() == CONTENT


@pytest.mark.parametrize("path", ["/missing", "/truncated"])
def test_download_file_http_error_leaves_no_file(server_url, tmp_path, path):
    dest = tmp_path / "asset.txt"
    with pytest.raises(httpx2.HTTPError):
        download_file(f"{server_url}{path}", dest)
    assert list(tmp_path.iterdir()) == []


def test_download_file_local(tmp_path):
    src = tmp_path / "src.txt"
    src.write_bytes(CONTENT)
    dest = tmp_path / "dest.txt"
    download_file(src, dest)
    assert dest.read_bytes() == CONTENT


def test_fetch_asset_http_failure_with_checksum(server_url, tmp_path, capsys):
    # A failed download must be reported, not crash or exit while checking
    # the checksum of the file that was never downloaded.
    fetch_asset(tmp_path, f"{server_url}/missing", Path("asset.txt"), "0" * 32)
    out = capsys.readouterr().out
    assert "Download failed: asset.txt" in out
    assert not (tmp_path / "asset.txt").exists()


def test_fetch_asset_http(server_url, tmp_path, capsys):
    fetch_asset(tmp_path, f"{server_url}/asset.txt", Path("assets/asset.txt"))
    assert (tmp_path / "assets" / "asset.txt").read_bytes() == CONTENT
    assert f"Downloaded asset {Path('assets/asset.txt')}" in capsys.readouterr().out
