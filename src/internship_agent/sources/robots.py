"""Reads robots.txt, where a site says which of its pages programs may open.

Python's own `urllib.robotparser` takes the first rule that fits. The standard (RFC 9309) wants the
longest one, and sites rely on that: 'Disallow: /' followed by 'Allow: /api/jobs' opens that part.
"""

import re

_NAME = "internship-agent"


def allows(robots: str, path: str) -> bool:
    """Whether the rules for this program, or else those for everybody, leave the path open."""
    groups = _groups(robots)
    rules = groups.get(_NAME, groups.get("*", []))
    fitting = [(len(rule), is_open) for is_open, rule in rules if _fits(rule, path)]
    return max(fitting)[1] if fitting else True  # of two equally long rules, the open one counts


def _groups(robots: str) -> dict[str, list[tuple[bool, str]]]:
    """For each program its rules. Several names in a row share the rules below them."""
    groups: dict[str, list[tuple[bool, str]]] = {}
    names: list[str] = []
    are_names_complete = True
    for line in robots.splitlines():
        field, _, value = (part.strip() for part in line.split("#")[0].partition(":"))
        field = field.lower()
        if field == "user-agent":
            names = [value.lower()] if are_names_complete else [*names, value.lower()]
            are_names_complete = False
            groups.setdefault(value.lower(), [])
        elif field in {"allow", "disallow"}:
            are_names_complete = True
            if value:  # An empty 'Disallow' forbids nothing.
                for name in names:
                    groups[name].append((field == "allow", value))
    return groups


def _fits(rule: str, path: str) -> bool:
    """'*' stands for anything, and '$' at the end for the end of the address."""
    pattern = ".*".join(re.escape(part) for part in rule.removesuffix("$").split("*"))
    return bool(re.match(pattern + ("$" if rule.endswith("$") else ""), path))
