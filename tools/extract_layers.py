#!/usr/bin/env python3
"""Export the office from the PSD without its people (the page draws its own) into web/office.webp and web/layers.js:
  LAYERS  every object in the office as its own sprite, in paint order, with the screen height of its
          lowest pixel per 4px column (so the page can tell whether it stands in front of a walker)
  MASK    which 4px floor cells are open floor (rows of 0/1)
usage: extract_layers.py path/to/office.psd"""
import base64, io, json, os, sys
from PIL import Image
from psd_tools import PSDImage

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HIDE_GROUPS = {"Agent labels", "Heads"}
HIDE_SIGNS = {"onboarding sign", "ideation sign", "strat sign", "Briefing sign", "prod studio sign",
              "locali sign", "reporting sign", "creative dept sign",
              "bible sign", "matrix sign", "Ad sign", "Ad sign copy", "KPI printer", "KV sign"}   # the labels on the printers
FLOOR = ("Background", "Floor", "carpet")
SUPPORT = ("table", "cabinet", "printer", "sofa", "bookcase", "desk")
psd = PSDImage.open(sys.argv[1]); W, H = psd.size

def shown(l):
    while l is not None and l is not psd:
        if not l.visible: return False
        l = l.parent
    return True
for l in psd.descendants():
    if l.name in HIDE_GROUPS and l.is_group() or l.name in HIDE_SIGNS or (l.name == "man3" and l.parent.name == "Group 12"):
        l.visible = False

PEOPLE_KEYS = ("man", "woman", "supervisor", "chatbot", "agent", "creative director")
def person(l):
    """desk / sit / back / stand for a layer that is a person, else None"""
    if "OnTable" in l.name: return "desk"
    if l.name == "3 peeps": return "trio"                       # three people merged into one layer
    if l.name.startswith("Layer 12") and 60 < l.size[0] < 75 and 150 < l.size[1] < 160: return "sit"
    if not (any(k in l.name.lower() for k in PEOPLE_KEYS) and 100 < l.size[1] < 260 and l.size[0] < 120): return None
    return "sit" if "Sit" in l.name else "back" if ("Back" in l.name or l.name == "chatbot") else "stand"
CHAIR = next(l for l in psd.descendants() if l.name == "chairLeftBack" and l.parent.name == "Group 6").composite().convert("RGBA")   # the same chair, with nobody in it
def chair_only(im):
    """swap a worker-on-chair sprite for the empty chair (the page draws its own worker on top)"""
    unit = im.width > 150; dy = im.height - 164 if unit else 0
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    if unit:                                             # this one has its desk attached: keep the desk, rub out the worker
        out = im.copy(); px = out.load()
        for y in range(out.height):
            for x in range(out.width):
                r, g, b, a = px[x, y]; yy = y - dy
                if not a: continue
                if x < 60: px[x, y] = (0, 0, 0, 0)
                elif x < 106 and 28 <= yy < 84 and ((r > 225 and g > 225 and b > 225) or (r > 190 and b > 190 and g < 215) or r + g + b < 150 or (b > r + 12 and b > g + 8)):
                    px[x, y] = (236, 228, 214, 255)
                elif x < 97 and 30 <= yy < 70 - (x - 60) * 0.42 and abs(r - 237) + abs(g - 227) + abs(b - 215) > 14:
                    px[x, y] = (237, 227, 215, 255)                # what is left of the worker's arms on the desk top (the keyboard goes with them)
                elif x < 84 and 84 <= yy < 132 and ((b > r + 30 and b > g + 20) or (r > 190 and b > 190 and g < 215) or r + g + b < 150):
                    px[x, y] = (206, 197, 183, 255)
    out.alpha_composite(CHAIR, (0, dy + 35))
    return out, dy

hidden = []
out, mask = [], Image.new("L", (W, H), 0)
for l in psd.descendants():
    if l.is_group() or not shown(l) or l.kind not in ("pixel", "smartobject", "shape"): continue
    if any(k.lower() in l.name.lower() for k in FLOOR): continue
    try: im = l.composite()
    except Exception: im = None
    if im is None: continue
    im = im.convert("RGBA"); x0, y0 = l.bbox[0], l.bbox[1]
    cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(W, x0 + im.width), min(H, y0 + im.height)
    if cx1 - cx0 < 2 or cy1 - cy0 < 2: continue
    im = im.crop((cx0 - x0, cy0 - y0, cx1 - x0, cy1 - y0)); a = im.getchannel("A")
    if not a.getbbox(): continue
    mask.paste(255, (cx0, cy0), a.point(lambda v: 255 if v > 24 else 0))
    # lowest opaque pixel per 4px column
    ap = a.load(); bot = []
    for c in range(0, im.width, 4):
        b = -1
        for x in range(c, min(c + 4, im.width)):
            for y in range(im.height - 1, -1, -1):
                if ap[x, y] > 60:
                    b = max(b, y); break
        bot.append(cy0 + b if b >= 0 else -1)
    known = [v for v in bot if v >= 0]
    if not known: continue
    for i in range(len(bot)):                      # fill empty columns from neighbours
        if bot[i] < 0:
            near = [bot[j] for j in range(len(bot)) if bot[j] >= 0]
            bot[i] = min(((abs(j - i), bot[j]) for j in range(len(bot)) if bot[j] >= 0))[1]
    def uri(i):
        buf = io.BytesIO(); i.save(buf, "WEBP", lossless=True, quality=100, method=6, exact=True)
        return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
    e = {"n": l.parent.name + "/" + l.name, "g": id(l.parent), "x": cx0, "y": cy0, "w": im.width, "h": im.height, "bot": bot}
    kind = person(l)
    if kind == "trio": e.update({"p": "stand", "hx": cx0 + 25, "hy": cy0 + 2})
    elif kind == "desk":
        ch, dy = chair_only(im); e.update({"p": "desk", "u": uri(ch), "dy": dy, "hx": cx0 + 44, "hy": cy0 + dy - 6})
    elif kind:
        xs = [x for y in range(0, min(14, im.height)) for x in range(im.width) if ap[x, y] > 128]
        e.update({"p": kind, "hx": cx0 + (sum(xs) // len(xs) if xs else im.width // 2), "hy": cy0})
    else:
        e["u"] = uri(im)
    if kind: l.visible = False; hidden.append(l)
    out.append(e)
    if kind == "trio":
        out.append(dict(e, p="stand", hx=cx0 + 92, hy=cy0 + 6))
        out.append(dict(e, p="back", hx=cx0 + 60, hy=cy0 + 34, bot=[v + 2 for v in bot]))

# things resting on furniture (cups, monitors, keyboards) take the depth of what they rest on
for e in out:
    cx, by = e["x"] + e["w"] / 2, max(e["bot"])
    for s in out:
        if s is e or s["g"] != e["g"] or not any(k in s["n"].split("/")[-1].lower() for k in SUPPORT): continue
        if s["x"] <= cx <= s["x"] + s["w"] and s["y"] <= by <= max(s["bot"]) and max(s["bot"]) > by:
            c = min(len(s["bot"]) - 1, max(0, int((cx - s["x"]) // 4)))
            e["bot"] = [max(v, s["bot"][c]) for v in e["bot"]]
for e in out: del e["g"]

if not os.environ.get("SKIP_BASE"):                          # the slow part; skip it when only the sprites changed
    psd.composite(force=True).convert("RGB").save(os.path.join(ROOT, "web", "office.webp"), "WEBP", lossless=True, quality=100, method=6)
print(len(hidden), "people taken out of the base")
mp = mask.load()
rows = ["".join("1" if all(mp[x, y] == 0 for x in range(cx, cx + 4) for y in range(cy, cy + 4)) else "0"
                for cx in range(0, W, 4)) for cy in range(0, H, 4)]
with open(os.path.join(ROOT, "web", "layers.js"), "w") as f:
    f.write("const LAYERS = " + json.dumps(out) + ";\nconst MASK = " + json.dumps(rows) + ";\n")
print(len(out), "layers", os.path.getsize(os.path.join(ROOT, "web", "layers.js")) // 1024, "KB")
