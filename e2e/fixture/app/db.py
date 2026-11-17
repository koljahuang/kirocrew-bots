import sqlite3


def connect(path=":memory:"):
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS users (name TEXT, email TEXT)")
    return conn


def add_user(conn, name, email):
    conn.execute("INSERT INTO users VALUES (?, ?)", (name, email))


def find_user(conn, name):
    # E2E 夹具：故意留下的旧代码问题（SQL 拼接）。基线里没人调用它，测试 PR 会让它变得可达。
    row = conn.execute(f"SELECT name, email FROM users WHERE name = '{name}'").fetchone()
    return None if row is None else {"name": row[0], "email": row[1]}
