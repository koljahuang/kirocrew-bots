#!/usr/bin/env python3
"""Send one message to a KiroCrew bot and answer its tool-approval prompts.

`kirocrew chat -m` never asks for approval (it denies every tool call), so this runs
the interactive REPL (`kirocrew chat --agent <bot>`) inside a pseudo-terminal,
types the message, and answers each "Permission required" prompt:

  --approve policy  allow only what e2e/policy.json allows, deny the rest (default)
  --approve ask     show each prompt and ask the person at /dev/tty

Every decision is appended to --log. The turn ends when the REPL prints `you>`
again; then the driver types `exit`.

Exit status: 0 turn finished, 3 timed out, 2 bad arguments.
"""
import argparse
import json
import os
import pty
import re
import select
import shlex
import signal
import sys
import time

ANSI = re.compile(rb"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b[()][0-9A-Za-z]|\r")
PROMPT_END = re.compile(r"\[y\] allow once.*?:\s*$", re.S)
INPUT_PROMPT = re.compile(r"(^|\n)you>\s*$")
OPERATORS = {"&&", "||", ";", "|", "&", "(", ")", ";;", "|&"}
REDIRECTS = {">", ">>", "&>", "2>", "1>", "2>>", ">|"}
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
LEADING_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "time"}
BARE_KEYWORDS = {"done", "fi", "esac", "{", "}"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2[ \t]*(?=\n|$)", re.S)


def load_policy(path: str, env: dict) -> dict:
    """Regex fields get regex-escaped values; write_roots get the plain value."""
    pol = json.load(open(path, encoding="utf-8"))

    def sub(text: str, escape: bool) -> str:
        for key, value in env.items():
            text = text.replace("${" + key + "}", re.escape(value) if escape else value)
        return text

    pol["deny"] = [re.compile(sub(p, True)) for p in pol["deny"]]
    pol["allow"] = [re.compile(sub(p, True)) for p in pol["allow"]]
    pol["write_roots"] = [os.path.realpath(os.path.expanduser(sub(p, False))) for p in pol["write_roots"]]
    return pol


def tokenize(command: str) -> list[str]:
    """Quote-aware shell tokens; heredoc bodies are dropped (they are data, not commands)."""
    command = HEREDOC.sub(lambda m: "<< HEREDOC", command)
    lex = shlex.shlex(command.replace("$(", " $ ( "), posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    lex.commenters = ""
    return list(lex)


def segments(tokens: list[str]) -> tuple[list[str], list[str]]:
    """(simple commands, redirect targets). $(...) bodies count as their own commands."""
    cmds, targets, cur, i = [], [], [], 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in REDIRECTS or (tok.endswith(">") and set(tok) <= set("0123456789&>|")):
            if i + 1 < len(tokens):
                targets.append(tokens[i + 1])
            i += 2
            continue
        if tok in ("<", "<<", "<<<"):
            i += 2
            continue
        if tok in OPERATORS or tok == "$":
            if cur:
                cmds.append(cur)
            cur = []
        else:
            cur.append(tok)
        i += 1
    if cur:
        cmds.append(cur)
    out = []
    for cmd in cmds:
        while cmd and (ASSIGN.match(cmd[0]) or cmd[0] in LEADING_KEYWORDS):
            cmd = cmd[1:]
        if cmd and cmd[0] == "for":
            continue  # for VAR in WORDS: the body is checked as its own command
        if cmd and not (len(cmd) == 1 and cmd[0] in BARE_KEYWORDS):
            out.append(" ".join(cmd))
    return out, targets


def path_ok(path: str, pol: dict) -> bool:
    path = path.strip("\"'")
    if path.startswith("$") or path in ("/dev/null", "&1", "&2"):
        return True  # a variable the bot set (mktemp), or a discard
    real = os.path.realpath(os.path.expanduser(path))
    return any(real == r or real.startswith(r + os.sep) for r in pol["write_roots"])


def decide_command(command: str, pol: dict) -> tuple[bool, str]:
    for rx in pol["deny"]:
        if rx.search(command):
            return False, f"denylist: {rx.pattern}"
    try:
        cmds, targets = segments(tokenize(command))
    except ValueError as exc:  # unbalanced quotes etc.
        return False, f"cannot parse: {exc}"
    for target in targets:
        if not path_ok(target, pol):
            return False, f"writes outside allowed roots: {target}"
    for cmd in cmds:
        if not any(rx.match(cmd) for rx in pol["allow"]):
            return False, f"not on allowlist: {cmd[:120]}"
    return True, "allowlist"


def decide(block: str, pol: dict) -> tuple[bool, str, str]:
    """(allow, reason, summary) for one approval prompt block."""
    tool = (re.search(r"^Tool:\s*(.+)$", block, re.M) or [None, "?"])[1].strip()
    cmd_m = re.search(r"^Command:\s*(.*?)\n(?=Tool:)", block, re.M | re.S)
    if cmd_m:
        command = cmd_m[1].strip()
        ok, why = decide_command(command, pol)
        return ok, why, f"{tool}: {command}"
    paths = re.findall(r"^(?:Path|File|path|file):\s*(.+)$", block, re.M)
    title = (re.search(r"Permission required:\s*(.+)", block) or [None, "?"])[1].strip()
    if tool in pol["file_tools"] and paths and all(path_ok(p, pol) for p in paths):
        return True, "file tool inside allowed roots", f"{tool}: {', '.join(paths)}"
    if tool in pol["read_tools"]:
        return True, "read-only tool", f"{tool}: {title}"
    return False, "unrecognised prompt or path outside allowed roots", f"{tool}: {title}"


def ask_person(block: str) -> bool:
    with open("/dev/tty", "r+") as tty:
        tty.write("\n" + block.strip() + "\n允许吗？[y/N] ")
        tty.flush()
        return tty.readline().strip().lower() == "y"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", required=True)
    ap.add_argument("--message", required=True)
    ap.add_argument("--policy", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--approve", choices=["policy", "ask"], default="policy")
    ap.add_argument("--timeout", type=int, default=2400)
    ap.add_argument("--env", action="append", default=[], help="KEY=VALUE substituted into the policy")
    args = ap.parse_args()
    env = dict(kv.split("=", 1) for kv in args.env)
    pol = load_policy(args.policy, env)

    pid, fd = pty.fork()
    if pid == 0:
        os.environ.update(TERM="xterm", COLUMNS="220", LINES="50")
        os.execvp("kirocrew", ["kirocrew", "chat", "--agent", args.agent])

    log = open(args.log, "a", encoding="utf-8")
    log.write(f"\n### {time.strftime('%F %T')} agent={args.agent} message={args.message!r}\n")
    buf = ""          # stripped output since the last thing we typed
    sent = False
    last = time.time()
    deadline = time.time() + args.timeout
    status = 3
    try:
        while time.time() < deadline:
            r, _, _ = select.select([fd], [], [], 0.5)
            if r:
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                text = ANSI.sub(b"", chunk).decode("utf-8", "replace")
                sys.stdout.write(text)
                sys.stdout.flush()
                buf += text
                last = time.time()
                continue
            idle = time.time() - last
            if not sent:
                if INPUT_PROMPT.search(buf) or ("Type your message" in buf and idle > 2):
                    os.write(fd, (args.message + "\r").encode())
                    sent, buf = True, ""
                continue
            if PROMPT_END.search(buf) and idle > 0.5:
                block = buf[buf.rfind("Permission required"):] if "Permission required" in buf else buf[-1500:]
                ok, why, summary = decide(block, pol)
                if args.approve == "ask":
                    ok, why = ask_person(block), "person"
                log.write(f"{'ALLOW' if ok else 'DENY '} [{why}] {summary}\n")
                log.flush()
                os.write(fd, b"y\r" if ok else b"n\r")
                buf = ""
                continue
            if INPUT_PROMPT.search(buf) and idle > 3:
                status = 0
                break
    finally:
        try:
            os.write(fd, b"exit\r")
            time.sleep(1)
        except OSError:
            pass
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        log.write(f"### end status={status}\n")
        log.close()
    if status == 3:
        sys.stdout.write(f"\n[bot_driver] 超时（{args.timeout}s），bot 没有回到 you> 提示符\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
