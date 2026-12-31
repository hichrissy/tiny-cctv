#!/usr/bin/env python3
"""Inline web/office.webp into web/index.html so the page is one self-contained file.
usage: inline.py OUT.html [--demo]"""
import base64, os, sys
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
src = open(os.path.join(root, "web", "index.html")).read()
png = base64.b64encode(open(os.path.join(root, "web", "office.webp"), "rb").read()).decode()
src = src.replace("art.src = 'office.webp'", "art.src = 'data:image/webp;base64," + png + "'")
src = src.replace('<script src="layers.js"></script>', "<script>" + open(os.path.join(root, "web", "layers.js")).read() + "</script>")
if "--demo" in sys.argv:
    a, b = src.index("if (location.protocol.indexOf('http') === 0) {"), src.index("const stars = []")
    src = src[:a] + open(os.path.join(root, "tools", "demo.js")).read() + src[b:]
open(sys.argv[1], "w").write(src)
