#!/usr/bin/env python3
"""Check checked-in Markdown links and section anchors without network access."""
from collections import Counter
from functools import lru_cache
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import unquote, urlsplit

LINK = re.compile(r"\]\(\s*(?:<([^>\n]+)>|([^\s()]+))")
DEFINITION = re.compile(r"(?m)^\s{0,3}\[[^\]\n]+\]:\s*(?:<([^>\n]+)>|([^\s]+))")
HEADING = re.compile(r"(?m)^[ ]{0,3}#{1,6}[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
HTML_ANCHOR = re.compile(r"""<(?:a|h[1-6])\b[^>]*\b(?:id|name)=["']([^"']+)["']""")
FENCE = re.compile(r"^[ ]{0,3}(\x60{3,}|~{3,})")
# Older documents use GitHub's repository-relative routes for these pages.
GITHUB_ROUTES = ("../../releases/", "../../issues/")


@lru_cache
def markdown(path):
    result = []
    fence = None
    for line in path.read_text(encoding="utf-8").splitlines():
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = None
        elif marker:
            fence = marker[1]
        else:
            result.append(line)
    return "\n".join(result)


@lru_cache
def anchors(path):
    body = markdown(path)
    found = set(HTML_ANCHOR.findall(body))
    counts = Counter()
    for title in HEADING.findall(body):
        title = re.sub(r"<[^>]+>", "", title)
        slug = re.sub(r"[^\w-]", "", title.lower().replace(" ", "-"))
        suffix = counts[slug]
        found.add(f"{slug}-{suffix}" if suffix else slug)
        counts[slug] += 1
    return found


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "*.md"])
    files = [Path(p.decode("utf-8")) for p in tracked.split(b"\0") if p]
    root = Path.cwd().resolve()
    errors = 0
    for source in files:
        body = markdown(source)
        destinations = set(LINK.findall(body)) | set(DEFINITION.findall(body))
        for angle, bare in sorted(destinations):
            link = angle or bare
            url = urlsplit(link)
            if url.scheme or url.netloc or link.startswith(GITHUB_ROUTES):
                continue
            if url.path and PurePosixPath(url.path).is_absolute():
                continue
            target = (source.parent / unquote(url.path)).resolve() if url.path else source.resolve()
            if not target.is_relative_to(root) or not target.exists():
                problem = "missing repository path"
            elif url.fragment and target.suffix.lower() == ".md" and unquote(url.fragment) not in anchors(target):
                problem = "missing Markdown anchor"
            else:
                continue
            print(f"{source}: {problem}: {link}")
            errors += 1
    print(f"Checked links and anchors in {len(files)} Markdown files.")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
