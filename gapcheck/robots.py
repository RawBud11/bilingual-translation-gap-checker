"""A small robots.txt matcher that follows RFC 9309.

Why not urllib.robotparser? On Python 3.11-3.13 it uses the first rule that
matches (not the longest) and does not understand * or $, so it allowed pages
a site had disallowed. This file is short on purpose and behaves the same on
every Python version.

Rules:
- Use the group(s) whose User-agent matches our product token
  (case-insensitive). If none, use the "*" group(s). Matching groups are merged.
  Consecutive User-agent lines share one group; only Allow/Disallow end it.
- The longest matching Allow/Disallow path wins. On a tie, Allow wins.
- "*" matches any run of characters; "$" at the end anchors the end of the URL.
  An encoded "%2A" is a plain character, not a wildcard.
- Paths are case-sensitive and compared after percent-encoding normalisation.
- An empty Disallow allows everything. No matching rule = allowed.
- /robots.txt itself is always allowed.
"""

import math
import re
import string
from dataclasses import dataclass
from urllib.parse import urlsplit

UNRESERVED = set(string.ascii_letters + string.digits + "-._~")
_ESCAPE = re.compile(r"%([0-9A-Fa-f]{2})")


def normalise(text):
    """Same spelling for the same path, without changing its meaning.

    - %XX of an unreserved character is decoded ("%7E" -> "~", "%2d" -> "-");
    - every other %XX stays encoded, in upper case ("%2f" -> "%2F", so an
      encoded slash never turns into a real one);
    - non-ASCII characters, spaces and control characters are %-encoded as UTF-8.
    """
    out, i = [], 0
    while i < len(text):
        escape = _ESCAPE.match(text, i)
        if escape:
            char = chr(int(escape.group(1), 16))
            out.append(char if char in UNRESERVED else "%" + escape.group(1).upper())
            i += 3
            continue
        char = text[i]
        if 0x20 < ord(char) < 0x7F:
            out.append(char)
        else:
            out.append("".join(f"%{b:02X}" for b in char.encode("utf-8")))
        i += 1
    return "".join(out)


def wildcard_match(pattern, path):
    """True if path starts with pattern. '*' = any run of characters, final '$' = end.

    Linear time: the pieces between '*' are found left to right with str.find,
    so no pattern can make it backtrack (a regex with many '.*' can).
    """
    anchored = pattern.endswith("$")
    if anchored:
        pattern = pattern[:-1]
    pieces = pattern.split("*")
    if not path.startswith(pieces[0]):
        return False
    if len(pieces) == 1:
        return path == pattern if anchored else True
    pos = len(pieces[0])
    for piece in pieces[1:-1]:
        found = path.find(piece, pos)
        if found < 0:
            return False
        pos = found + len(piece)
    last = pieces[-1]
    if anchored:   # the last piece must end the path, after what we already matched
        return path.endswith(last) and len(path) - len(last) >= pos
    return path.find(last, pos) >= 0


@dataclass
class Rule:
    allow: bool
    pattern: str

    def __post_init__(self):
        self.pattern = normalise(self.pattern)


@dataclass
class RobotsRules:
    rules: list
    crawl_delay: float | None = None

    def allowed(self, url):
        parts = urlsplit(url)
        path = parts.path or "/"
        if path == "/robots.txt":
            return True
        target = normalise(path + ("?" + parts.query if parts.query else ""))
        best = None   # (length, allow)
        for rule in self.rules:
            if wildcard_match(rule.pattern, target):
                candidate = (len(rule.pattern), rule.allow)   # True > False: Allow wins a tie
                if best is None or candidate > best:
                    best = candidate
        return True if best is None else best[1]


def _groups(text):
    """Yield (agents, lines) for each group. lines are (key, value) pairs."""
    agents, lines, in_rules = [], [], False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "sitemap":
            continue   # not part of any group, so it must not split one
        if key == "user-agent":
            if in_rules:   # a User-agent after Allow/Disallow starts a new group
                yield agents, lines
                agents, lines, in_rules = [], [], False
            agents.append(value.lower())
        elif agents:
            lines.append((key, value))
            # Only rules end the list of agents; Crawl-delay stays with the group.
            in_rules = in_rules or key in ("allow", "disallow")
    if agents:
        yield agents, lines


def parse_robots(text, token):
    """Build the rules that apply to the crawler whose product token is `token`."""
    text = text.lstrip("﻿")   # a UTF-8 BOM would hide the first User-agent line
    token = token.lower()
    ours, star = [], []
    for agents, lines in _groups(text):
        # "translation-gap-checker/0.1" in a robots.txt still names our token.
        if any(agent.split("/")[0] == token for agent in agents):
            ours.extend(lines)
        elif "*" in agents:
            star.extend(lines)
    chosen = ours or star
    rules, delay = [], None
    for key, value in chosen:
        if key in ("allow", "disallow") and value:   # empty Disallow = allow all
            rules.append(Rule(key == "allow", value))
        elif key == "crawl-delay" and delay is None:
            try:
                number = float(value)
            except ValueError:
                continue
            if math.isfinite(number) and number >= 0:
                delay = number
    return RobotsRules(rules, delay)
