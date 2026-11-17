import unittest
from types import SimpleNamespace
from unittest import mock

from app import db, server


def call(path, query=""):
    status = {}
    body = server.app({"PATH_INFO": path, "QUERY_STRING": query}, lambda s, h: status.setdefault("s", s))
    return status["s"], b"".join(body).decode()


class ServerTest(unittest.TestCase):
    def test_user(self):
        db.add_user(server.CONN, "carol", "carol@example.com")
        self.assertIn("carol@example.com", call("/user", "name=carol")[1])

    def test_ping(self):
        with mock.patch.object(server.subprocess, "run", return_value=SimpleNamespace(stdout="pong")):
            self.assertEqual(call("/ping", "host=example.com"), ("200 OK", "pong"))


if __name__ == "__main__":
    unittest.main()
