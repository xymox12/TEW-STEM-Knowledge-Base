"""Decl editing: kit strings, cloth stripping, line endings, prop move."""
import re

from .util import Fail

KIT_RE = r'(\t\t\t"%s"\s*=\s*")([^"]*)(")'


def edit_kits(text, kits):
    for key, value in kits.items():
        pat = re.compile(KIT_RE % re.escape(key))
        text, n = pat.subn(lambda m: m.group(1) + value + m.group(3), text,
                           count=1)
        if n != 1:
            raise Fail("kit %r not found in the decl" % key)
    return text


def strip_cloth(text):
    i = re.search(r"(?m)^\s*cloth\s*\{", text)
    if not i:
        raise Fail("no cloth block found")
    start = i.start()
    j = text.index("{", i.start())
    depth = 0
    end = None
    for k in range(j, len(text)):
        if text[k] == "{":
            depth += 1
        elif text[k] == "}":
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    if end is None:
        raise Fail("unbalanced cloth block")
    if text[end:end + 2] == "\r\n":
        end += 2
    elif text[end:end + 1] in ("\r", "\n"):
        end += 1
    return text[:start] + text[end:]


def apply_newlines(text, mode):
    if mode == "preserve":
        return text
    if mode == "lf":
        return text.replace("\r\n", "\n")
    if mode == "crlf":
        return re.sub(r"(?<!\r)\n", "\r\n", text)
    raise Fail("unknown newlines mode %r" % mode)


def player_decl(stock_bytes, prof):
    text = stock_bytes.decode("latin-1")
    if text.count("Heads ") != 1:
        raise Fail("player decl: expected one Heads kit block")
    text = edit_kits(text, prof["decl"]["kits"])
    text = strip_cloth(text)
    text = apply_newlines(text, prof["decl"].get("newlines", "preserve"))
    depth = 0
    for ch in text:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise Fail("player decl: unbalanced braces")
    if depth:
        raise Fail("player decl: unbalanced braces (%d)" % depth)
    return text.encode("latin-1")


def prop_clean(stock_bytes):
    text = strip_cloth(stock_bytes.decode("latin-1"))
    if "materialSet {" in text and "materialSets" not in text:
        raise Fail("prop decl: materialSets block damaged")
    return text.encode("latin-1")


def prop_ref(prof):
    """The name a player decl uses inside `prop "<ref>"`."""
    p = prof["target"]["prop_decl_entry"]
    marker = "generated/decls/md6def/"
    p = p.split(marker, 1)[1] if marker in p else p.rsplit("/", 1)[-1]
    return p[:-len(".decl")] if p.endswith(".decl") else p


def move_prop(player_bytes, prof):
    """Move the head prop with the decl's prop trans only."""
    text = player_bytes.decode("latin-1")
    ref = prop_ref(prof)
    i = text.find('prop "%s"' % ref)
    if i < 0:
        raise Fail("prop %r not found in the player decl" % ref)
    j = text.find("trans (", i)
    k = text.find(")", j)
    if not (i < j < k):
        raise Fail("no trans inside the prop block")
    t = prof["prop"].get("far", {}).get("trans", [0, 0, -10000])
    new = "trans ( %g %g %g )" % (t[0], t[1], t[2])
    out = text[:j] + new + text[k + 1:]
    return out.encode("latin-1")
