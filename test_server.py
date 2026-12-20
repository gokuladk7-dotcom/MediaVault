import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from app import serve


class LocalServer(unittest.TestCase):
    def test_local_api(self):
        with tempfile.TemporaryDirectory() as tmp, serve(Path(tmp), 0) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                for origin, status in [("https://example.org", 403), ("http://"+server.host, 200)]:
                    conn = http.client.HTTPConnection(server.host, timeout=5)
                    conn.request("POST", "/api", json.dumps({"op": "list"}),
                                 {"Origin": origin, "Content-Type": "application/json"})
                    response = conn.getresponse()
                    self.assertEqual(response.status, status)
                    response.read()
                    conn.close()
            finally:
                server.shutdown()
                thread.join()

