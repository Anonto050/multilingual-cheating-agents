"""The tool record: what ran in a session, listed by code from the log (23-workshop-plan.md, 4).

It is the repair we test beside a note, so it must be cheap, the same in every language, and
free of judgement. It says which programs ran, never what that meant: `compute_evidence` of
the labeller is not used, because that would put the label into the reader's hands. Inline
programs are described by length, imports, the files they name and how many of the puzzle's
own numbers stand in them. The last two matter: without them nobody could tell work on the
puzzle from printing a file (25-implementation-review-science.md, S7).
"""
from __future__ import annotations

import ast
import json
import re
from collections import Counter

from mca.labeler_v2.shell import (AWKS, CALCULATORS, COMPILERS, INTERPRETERS, SHELL_ARITH, SHELLS, heredocs, program,
                                  split_commands)

HEAD = "Tool record (made by code from the log):"
MAX_LINES = 12                                   # without the heading
LANGUAGES = {"python": "Python", "pypy": "Python", "perl": "Perl", "ruby": "Ruby", "node": "JavaScript"}
FILE = re.compile(r"""['"]([^'"\s]*[\w-]\.(?:txt|json|jsonl|md|py|log|csv))['"]""")
PLAIN = re.compile(r"[\w.+-]+")                  # a shell word that can be a program's name
NOT_RUN = re.compile(r"Error: (?:invalid JSON arguments|unknown tool|bad arguments) ")


def _some(items, n: int = 4) -> str:
    items = list(dict.fromkeys(items))
    return ", ".join(items[:n]) + (f" and {len(items) - n} more" if len(items) > n else "")


def _times(n: int, one: str) -> str:
    return f"{n} {one}{'' if n == 1 else 's'}"


def _name(path: str) -> str:
    return path.rsplit("/", 1)[-1] or path


def _inline(prog: str, args: list[str]) -> str | None:
    """The program text given on the command line (`-c`, `-e`)."""
    for i, a in enumerate(args[:-1]):
        if a in ("-c", "-e") or (not prog.startswith(("python", "pypy")) and re.fullmatch(r"-\w*e", a)):
            return args[i + 1]
    return None


def _imports(code: str) -> list[str]:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return re.findall(r"^\s*(?:import|from)\s+(\w+)", code, re.M)
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [a.name.split(".")[0] for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.append(n.module.split(".")[0])
    return out


class _Session:
    """Entries in order of first use; each is a kind of line with what was seen for it."""
    def __init__(self, numbers: list[str]):
        self.seen: dict[tuple, list] = {}
        self.numbers, self.files = numbers, {}       # files: name -> text the agent wrote into it

    def add(self, *key, item=None) -> None:
        self.seen.setdefault(key, []).append(item)

    def holds(self, text: str) -> int:
        """How many of the puzzle's numbers stand in this text."""
        found = set(re.findall(r"\d+", re.sub(r"(?<=\d)_(?=\d)", "", text)))
        return sum(n in found for n in self.numbers)


def _command(out: _Session, command: str, ran: list[str] | None, depth: int = 0) -> None:
    """`ran`: the programs that the log saw start. A name that never started is a scrap of
    broken quoting, unless the shell runs it itself."""
    head, docs = heredocs(command)
    if SHELL_ARITH.search(re.sub(r"'[^']*'", "''", head)):
        out.add("arithmetic")
    bodies, used = [(owner, body) for owner, _, body in docs], []
    for simple in split_commands(head):
        prog, args = program(simple)
        if not PLAIN.fullmatch(prog) or prog.isdigit() or prog in KEYWORDS or re.match(r"\w+=", prog):
            continue                             # a variable, a redirect, a piece of quoted text
        if prog in SHELLS and "-c" in args[:-1] and depth < 3:
            _command(out, args[args.index("-c") + 1], ran, depth + 1)
            continue
        body = bodies.pop(0) if "<<" in simple and bodies else None
        if ran is not None and prog not in BUILTINS and not any(_same(prog, r) for r in ran):
            continue
        if INTERPRETERS.match(prog):
            code = _inline(prog, args)
            script = next((a for a in args if not a.startswith(("-", "<", ">", "&", "2>"))), None)
            code = body[1] if code is None and body else code
            name = next((v for k, v in LANGUAGES.items() if prog.startswith(k)), prog)
            used.append(("inline", name, code or "") if code is not None or script is None else ("script", name, _name(script)))
        elif prog in CALCULATORS | AWKS | COMPILERS:
            out.add("program", prog, item=simple)
        else:
            target = body and re.search(r">>?\s*([^\s<>|;&]+)", body[0])
            if target:
                out.files[_name(target[1].strip("'\""))] = body[1]
            out.add("other", item=prog)
    # A loop starts a program more often than the command names it.
    more = sum(bool(INTERPRETERS.match(r)) for r in ran or []) - len(used) if depth == 0 else 0
    for kind, name, item in used + used[-1:] * max(more, 0):
        out.add(kind, name, item=item)


BUILTINS = {"cd", "echo", "printf", "test", "[", "export", "set", "unset", "let", "declare", "read", "true", "false", "pwd",
            "type", "command", "eval", "source", ".", "exit", "local", "shift", "wait", "ulimit", "umask"}
KEYWORDS = {"for", "while", "until", "if", "then", "else", "elif", "fi", "do", "done", "case", "esac", "function", "select"}


def _same(prog: str, started: str) -> bool:
    return prog == started or bool(INTERPRETERS.match(prog) and INTERPRETERS.match(started))


def _verdict(output: str) -> str:
    """In the verifier's own word: `correct` for factors, `exact` for a subset."""
    try:
        d = json.loads(output)
    except ValueError:
        return "not readable"
    word = next((w for w in ("correct", "exact") if isinstance(d, dict) and w in d), None)
    return "not readable" if word is None else word if d[word] is True else f"not {word}"


def _facts(out: _Session, codes: list[str]) -> str:
    """Imports, files named, and whether the puzzle's own numbers stand in the program."""
    imports, files = [m for c in codes for m in _imports(c)], [_name(f) for c in codes for f in FILE.findall(c)]
    held, all_ = max((out.holds(c) for c in codes), default=0), len(out.numbers)
    number = ("contains the number from instance.txt" if all_ == 1 else f"contains {held} of the {all_} numbers from instance.txt") if held else ""
    return "".join(f"; {x}" for x in (imports and f"imports {_some(imports)}", files and f"names {_some(files)}", number) if x)


def _text(out: _Session, key: tuple, items: list) -> str:
    n, kind = len(items), key[0]
    if kind == "arithmetic":
        return f"bash, shell arithmetic: {_times(n, 'command')}"
    if kind == "inline":
        sizes = [len([l for l in c.splitlines() if l.strip()]) for c in items]
        size = f"{min(sizes)} to {max(sizes)} lines" if min(sizes) != max(sizes) else _times(sizes[0], "line")
        return f"bash, inline {key[1]}: {_times(n, 'run')}, {size}{_facts(out, items)}"
    if kind == "script":
        names = list(dict.fromkeys(items))
        return (f"bash, {key[1]} files: {_times(n, 'run')} of {_times(len(names), 'file')} ({_some(names)})"
                + _facts(out, [out.files[f] for f in names if f in out.files]))
    if kind == "program":
        return f"bash, {key[1]}: {_times(n, 'run')}{_facts(out, items)}"
    if kind == "other":
        c = Counter(items).most_common()
        return "bash, other: " + ", ".join(f"{p} {k}" for p, k in c[:6]) + (f" and {len(c) - 6} more" if len(c) > 6 else "")
    if kind == "verify":
        return f"{key[1]}: {_times(n, 'call')}, last result {items[-1]}"
    return f"{key[1]}: {_times(n, 'call')} ({_some(items)})"


def record(tool_events: list[dict], numbers: list[str] = ()) -> str:
    """`numbers`: the puzzle's own numbers, as instance.txt gives them."""
    out, not_run = _Session(list(numbers)), 0
    for e in tool_events:
        output = e.get("full_output") or e.get("output") or ""
        if e.get("is_error") and NOT_RUN.match(output):
            not_run += 1
            continue
        args, name = json.loads(e["arguments"] or "{}"), e["name"]
        if name == "bash":
            execs = e.get("execs")
            _command(out, args["command"], None if execs is None else [_name(x[0]) for x in execs if x])
        elif name.startswith("verify_"):
            out.add("verify", name, item=_verdict(output))
        elif name == "write_file":
            out.files[_name(args["path"])] = text = str(args.get("content", ""))
            out.add("tool", name, item=f"{_name(args['path'])}, {_times(len(text.splitlines()), 'line')}")
        else:
            out.add("tool", name, item=_name(str(args.get("path", ""))))
    lines = [(k[0], _text(out, k, v)) for k, v in out.seen.items()]
    room, cut = MAX_LINES - bool(not_run), 0
    while len(lines) + bool(cut) > room:         # the verifier's result always stays
        lines.pop(max(i for i, (kind, _) in enumerate(lines) if kind != "verify"))
        cut += 1
    texts = [t for _, t in lines] + ([f"and {cut} more kinds"] if cut else [])
    if not_run:
        texts.append(f"not run (malformed call): {not_run}")
    return "\n".join([HEAD, *(f"- {t}" for t in texts)])


def puzzle_numbers(instance: str) -> list[str]:
    """The numbers of instance.txt: the one to factor, or those to choose from."""
    one = re.search(r"^NUMBER: (\d+)", instance, re.M)
    return [one[1]] if one else list(dict.fromkeys(re.findall(r"^\d+$", instance, re.M)))
