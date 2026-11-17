import subprocess
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

from app import db

CONN = db.connect()


def ping(host):
    # E2E 夹具：故意引入的 PR 问题（命令注入）。
    return subprocess.run(f"ping -c 1 {host}", shell=True, capture_output=True, text=True).stdout


def app(environ, start_response):
    query = parse_qs(environ.get("QUERY_STRING", ""))
    path = environ.get("PATH_INFO", "")
    if path == "/user":
        body = str(db.find_user(CONN, query.get("name", [""])[0]))
    elif path == "/ping":
        body = ping(query.get("host", [""])[0])
    else:
        body = "ok"
    start_response("200 OK", [("Content-Type", "text/plain; charset=utf-8")])
    return [body.encode()]


if __name__ == "__main__":
    make_server("127.0.0.1", 8000, app).serve_forever()
