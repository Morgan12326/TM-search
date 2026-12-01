# -*- coding: utf-8 -*-
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from app import server


class SliceApiTests(unittest.TestCase):
    """按字符取片段的 /api/slice 接口。"""

    @classmethod
    def setUpClass(cls):
        cls.store = server.Store()
        server.store.STORE = cls.store
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_address[1]
        cls.doc_id = 1308
        start, end = cls.store.doc_span[cls.doc_id]
        cls.doc_chars = end - start

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)

    def get_json(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as response:
            self.assertEqual(200, response.status)
            return json.loads(response.read().decode("utf-8"))

    def get_code(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_slice_by_length_returns_requested_span(self):
        data = self.get_json("/api/slice?id=%d&start=0&len=600" % self.doc_id)

        self.assertEqual(self.doc_id, data["id"])
        self.assertEqual(self.doc_chars, data["doc_chars"])
        self.assertEqual(0, data["start"])
        self.assertEqual(600, data["end"])
        self.assertEqual(600, data["chars"])
        self.assertTrue(data["text"])
        # 起点在文档开头不加前省略号，终点未到结尾则补后省略号。
        self.assertFalse(data["text"].startswith("…"))
        self.assertTrue(data["text"].endswith("…"))

    def test_slice_default_length_is_600(self):
        data = self.get_json("/api/slice?id=%d" % self.doc_id)

        self.assertEqual(0, data["start"])
        self.assertEqual(600, data["chars"])

    def test_slice_end_param_is_honoured(self):
        data = self.get_json("/api/slice?id=%d&start=0&end=200" % self.doc_id)

        self.assertEqual(0, data["start"])
        self.assertEqual(200, data["end"])
        self.assertEqual(200, data["chars"])

    def test_slice_continuation_adds_leading_ellipsis(self):
        data = self.get_json("/api/slice?id=%d&start=600&len=600" % self.doc_id)

        self.assertEqual(600, data["start"])
        self.assertEqual(1200, data["end"])
        self.assertTrue(data["text"].startswith("…"))

    def test_slice_clamps_to_document_end(self):
        tail_start = self.doc_chars - 42
        data = self.get_json("/api/slice?id=%d&start=%d&len=600" % (self.doc_id, tail_start))

        self.assertEqual(tail_start, data["start"])
        self.assertEqual(self.doc_chars, data["end"])
        self.assertEqual(42, data["chars"])
        # 尽头之后没有内容，不再补后省略号。
        self.assertFalse(data["text"].endswith("…"))

    def test_slice_plain_returns_text_body(self):
        json_data = self.get_json("/api/slice?id=%d&start=0&len=100" % self.doc_id)
        with urllib.request.urlopen(
            self.base + "/api/slice?id=%d&start=0&len=100&plain=1" % self.doc_id,
            timeout=10,
        ) as response:
            self.assertEqual(200, response.status)
            self.assertIn("text/plain", response.headers["Content-Type"])
            body = response.read().decode("utf-8")

        self.assertEqual(json_data["text"], body)

    def test_slice_snap_ends_at_sentence_boundary(self):
        data = self.get_json("/api/slice?id=%d&start=0&len=600&snap=1" % self.doc_id)

        self.assertTrue(data["snapped"])
        self.assertLessEqual(data["chars"], 600)
        self.assertGreaterEqual(data["chars"], 300)
        # 尾部省略号是接口补的，去掉后应以句末标点收尾。
        self.assertIn(data["text"].rstrip("…")[-1], "。！？…")

    def test_slice_without_snap_is_not_marked_snapped(self):
        data = self.get_json("/api/slice?id=%d&start=0&len=600" % self.doc_id)

        self.assertFalse(data["snapped"])
        self.assertEqual(600, data["chars"])

    def test_slice_unknown_document_returns_404(self):
        self.assertEqual(404, self.get_code("/api/slice?id=99999"))

    def test_slice_start_beyond_document_returns_416(self):
        self.assertEqual(416, self.get_code("/api/slice?id=%d&start=%d" % (self.doc_id, self.doc_chars + 1)))


if __name__ == "__main__":
    unittest.main()
