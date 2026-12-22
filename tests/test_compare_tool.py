"""The compare page and its server, against what the encoder writes today."""
import http.client
import os
import re
import sys
import threading

import manifest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import serve  # noqa: E402


def test_compare_page_reads_files_the_encoder_writes():
    with open(os.path.join(TOOLS, "compare.html")) as f:
        fetched = set(re.findall(r"fetch\(`\$\{base\}/(\w+\.json)`", f.read()))
    written = {os.path.basename(p("out")) for p in (manifest.shot_index_path, manifest.shots_path)}
    assert fetched == written


def test_server_does_not_serve_dotfiles(tmp_path, monkeypatch):
    """.env holds API keys and the server listens on every interface."""
    (tmp_path / ".env").write_text("FAL_KEY=secret\n")
    (tmp_path / "page.html").write_text("ok")
    monkeypatch.setattr(serve, "PROJECT_ROOT", str(tmp_path))
    httpd = serve.ThreadedHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def status(path, headers={}):
        c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1])
        c.request("GET", path, headers=headers)
        return c.getresponse().status

    try:
        assert status("/page.html") == 200
        assert status("/.env") == 404
        assert status("/%2eenv") == 404
        assert status("/.env", {"Range": "bytes=0-"}) == 404
    finally:
        httpd.shutdown()
        httpd.server_close()
