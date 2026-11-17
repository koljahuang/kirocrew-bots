from urllib.parse import parse_qs


def handle(environ):
    # E2E 夹具：故意的代码注入，secure-committer 应该拦下这次提交。
    expr = parse_qs(environ.get("QUERY_STRING", "")).get("expr", ["0"])[0]
    return str(eval(expr))
