"""Minimal S-expression reader/writer for KiCad files (atoms keep their quoting)."""
from __future__ import annotations

import re

_TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


class Q(str):
    """A quoted string atom."""


def parse(text: str):
    stack, cur = [], []
    for m in _TOK.finditer(text):
        t = m.group(0)
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        elif t.startswith('"'):
            cur.append(Q(t[1:-1].replace('\\"', '"').replace("\\\\", "\\")))
        else:
            cur.append(t)
    return cur[0] if len(cur) == 1 else cur


def _atom(a) -> str:
    if isinstance(a, Q):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(a, float):
        s = f"{a:.4f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(a)


def dump(x, ind: int = 0) -> str:
    if not isinstance(x, list):
        return _atom(x)
    simple = all(not isinstance(e, list) for e in x)
    if simple or len(x) <= 3 and all(not isinstance(e, list) or all(not isinstance(f, list) for f in e) for e in x):
        return "(" + " ".join(dump(e) for e in x) + ")"
    head = [dump(e) for e in x if not isinstance(e, list)]
    out = "(" + " ".join(head)
    for e in x:
        if isinstance(e, list):
            out += "\n" + "  " * (ind + 1) + dump(e, ind + 1)
    return out + "\n" + "  " * ind + ")"


def find(x, key):
    return [e for e in x if isinstance(e, list) and e and e[0] == key]


def first(x, key):
    r = find(x, key)
    return r[0] if r else None
