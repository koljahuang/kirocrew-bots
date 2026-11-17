import unittest

from app import db


class DbTest(unittest.TestCase):
    def test_find_user(self):
        conn = db.connect()
        db.add_user(conn, "alice", "alice@example.com")
        self.assertEqual(db.find_user(conn, "alice"), {"name": "alice", "email": "alice@example.com"})
        self.assertIsNone(db.find_user(conn, "bob"))


if __name__ == "__main__":
    unittest.main()
