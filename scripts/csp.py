#!/usr/bin/env python3
"""Writes the Content-Security-Policy meta tag into index.html.

Only scripts from this site, plus the inline <script> blocks of index.html itself (by SHA-256 hash), may run;
data may only be sent to this site and api.github.com. Run after every change to index.html:

    python3 scripts/csp.py            (also run by the deploy workflow, so a forgotten run can't break the site)
    python3 scripts/csp.py --check    (exit 1 if the tag is out of date)
"""
import base64, hashlib, os, re, sys

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "index.html")

POLICY = [
    "default-src 'none'",
    "script-src 'self' {hashes}",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src https://fonts.gstatic.com",
    # bank and coin logos
    "img-src 'self' data: blob: https://www.google.com https://*.gstatic.com https://icons.duckduckgo.com https://cdn.jsdelivr.net",
    "connect-src 'self' https://api.github.com https://gold.ngangom.org.uk",   # gold prices once the gold dashboard has its own address
    "manifest-src 'self'",
    "worker-src 'self'",
    "base-uri 'none'",
    "form-action 'none'",
    "object-src 'none'",
]
TAG = re.compile(r'<meta http-equiv="Content-Security-Policy" content="[^"]*">\n?')


def build(html):
    body = TAG.sub("", html)
    blocks = re.findall(r"<script>(.*?)</script>", body, flags=re.S)
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(b.encode()).digest()).decode() for b in blocks)
    tag = '<meta http-equiv="Content-Security-Policy" content="%s">\n' % "; ".join(POLICY).format(hashes=hashes)
    return body.replace('<meta charset="utf-8">\n', '<meta charset="utf-8">\n' + tag, 1), len(blocks)


if __name__ == "__main__":
    html = open(PATH, encoding="utf-8").read()
    new, n = build(html)
    if "Content-Security-Policy" not in new:
        sys.exit("could not place the CSP tag (no <meta charset=\"utf-8\"> line)")
    if "--check" in sys.argv:
        sys.exit(0 if new == html else "CSP tag is out of date: run python3 scripts/csp.py")
    if new != html:
        open(PATH, "w", encoding="utf-8").write(new)
    print(f"CSP: {n} inline scripts hashed")
