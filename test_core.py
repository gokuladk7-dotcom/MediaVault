import io
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from core import Store, normalize, extract, expired, connect, transfer


class Response(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status
        self.headers = Message()
        self.headers["Content-Type"] = "video/mp4"
        self.headers["Content-Length"] = str(len(data))
        self.headers["ETag"] = '"same"'
        self.headers["Content-Range"] = "bytes 3-5/6"
        self.getheader = self.headers.get


class Vault(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.store = Store(self.folder)

    def test_import(self):
        self.assertEqual(list(extract('{"saved":[{"href":"https://EXAMPLE.org#a"}]}', "json")), ["https://example.org/"])
        self.assertEqual(list(extract('name,url\nA,https://example.org', "csv")), ["https://example.org/"])
        result = self.store.call(dict(op="import", album="Music", kind="txt", text="https://x.org https://X.org/#a"))
        self.assertEqual(len(result["items"]), 1)

    def test_expiry(self):
        self.assertTrue(expired("https://x.org/?Expires=1234"))
        self.assertTrue(expired("https://x.org/?X-Amz-Date=20010101T000000Z&X-Amz-Expires=60"))
        self.assertFalse(expired("https://x.org/"))

    def test_network_boundary(self):
        for url in ("https://127.0.0.1/", "https://[::1]/", "http://example.org", "https://10.0.0.1/"):
            with self.assertRaises(ValueError):
                connect(url, {})
        for url in ("file:///secret", "https://user:pw@example.org", "https://a.org\\@b.org"):
            with self.assertRaises(ValueError):
                normalize(url)

    @patch("core.connect")
    def test_resume(self, mock):
        part = self.folder / "1.part"
        part.write_bytes(b"abc")
        mock.return_value = Response(b"def", 206)
        transfer("https://example.org", part, '"same"', lambda *args: None)
        self.assertEqual(part.read_bytes(), b"abcdef")
        self.assertEqual(mock.call_args.args[1]["Range"], "bytes=3-")

    @patch("core.connect")
    def test_incomplete(self, mock):
        response = Response(b"abc")
        response.headers.replace_header("Content-Length", "8")
        mock.return_value = response
        with self.assertRaises(ValueError):
            transfer("https://example.org", self.folder / "1.part", "", lambda *args: None)

    @patch("core.connect")
    def test_dedup_and_verify(self, mock):
        mock.side_effect = [Response(b"abc"), Response(b"abc")]
        items = self.store.call(dict(op="import", album="A", kind="txt",
                                     text="https://x.org/../../a https://x.org/b"))["items"]
        for item in items:
            self.store.busy.acquire()
            self.store.download({**item, "etag": ""})
        files = list(self.folder.glob("*.mp4"))
        self.assertEqual(len(files), 1)
        files[0].write_bytes(b"changed")
        self.assertEqual(self.store.call(dict(op="verify", id=2))["items"][0]["status"], "Failed")

    @patch("core.ssl.create_default_context")
    @patch("core.socket.create_connection")
    @patch("core.http.client.HTTPSConnection")
    def test_connection_lifetime(self, https, dial, tls):
        response = Response(b"abc")
        conn = https.return_value
        conn.getresponse.return_value = response
        conn.close.side_effect = response.close
        with connect("https://93.184.216.34/example.png", {}) as source:
            self.assertEqual(source.read(), b"abc")
            conn.close.assert_not_called()
        conn.close.assert_called_once()
        self.assertTrue(response.closed)
