#!/usr/bin/env python3
"""
Renima offline map packages — one ready file per province of Iraq.

Source: Geofabrik's Iraq extract of OpenStreetMap (iraq-latest.osm.pbf). For each province:
  1. osmium cuts the province's box out of the Iraq file;
  2. planetiler makes the map tiles (OpenMapTiles schema — the same as the app's map style) as one PMTiles file;
  3. this script writes the names, the roads and the bumps / checkpoints in exactly the form the app reads
     (the same small areas as the app: roads every 0.3°, names every 0.6°);
  4. everything goes into ONE zip per province, with its size and SHA-256 in manifest.json.

Usage: build.py --pbf iraq.osm.pbf --out dist --only halabja,erbil --version 2027.01.01 --planetiler planetiler.jar
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import sys
import time
import zipfile

import osmium

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROAD_STEP = 0.3
NAME_STEP = 0.6
ROAD_TYPES = set("motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|road|service|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link|pedestrian|footway|path|track".split("|"))
NAME_KEYS = ("place", "amenity", "shop", "tourism", "leisure", "healthcare", "office")
FORMAT = 1  # the package layout the app understands

# the 19 provinces of Iraq — the same ids and boxes as the app (so this one file is enough; provinces.json, if there,
# is used instead)
PROVINCES = [
 {
  "id": "duhok",
  "ku": "دهۆک",
  "ar": "دهوك",
  "en": "Duhok",
  "south": 36.55,
  "west": 42.35,
  "north": 37.4,
  "east": 44.4
 },
 {
  "id": "erbil",
  "ku": "هەولێر",
  "ar": "أربيل",
  "en": "Erbil",
  "south": 35.6,
  "west": 43.3,
  "north": 37.25,
  "east": 45.1
 },
 {
  "id": "sulaymaniyah",
  "ku": "سلێمانی",
  "ar": "السليمانية",
  "en": "Sulaymaniyah",
  "south": 34.8,
  "west": 44.55,
  "north": 36.45,
  "east": 46.35
 },
 {
  "id": "halabja",
  "ku": "هەڵەبجە",
  "ar": "حلبجة",
  "en": "Halabja",
  "south": 34.95,
  "west": 45.7,
  "north": 35.45,
  "east": 46.3
 },
 {
  "id": "kirkuk",
  "ku": "کەرکووک",
  "ar": "كركوك",
  "en": "Kirkuk",
  "south": 34.85,
  "west": 43.3,
  "north": 35.95,
  "east": 44.95
 },
 {
  "id": "mosul",
  "ku": "نەینەوا / مووسڵ",
  "ar": "نينوى / الموصل",
  "en": "Nineveh / Mosul",
  "south": 35.0,
  "west": 41.1,
  "north": 37.0,
  "east": 43.65
 },
 {
  "id": "diyala",
  "ku": "دیالە",
  "ar": "ديالى",
  "en": "Diyala",
  "south": 33.1,
  "west": 44.2,
  "north": 35.1,
  "east": 46.1
 },
 {
  "id": "salahaddin",
  "ku": "سەڵاحەدین",
  "ar": "صلاح الدين",
  "en": "Salahaddin",
  "south": 33.5,
  "west": 42.7,
  "north": 35.45,
  "east": 45.0
 },
 {
  "id": "anbar",
  "ku": "ئەنبار",
  "ar": "الأنبار",
  "en": "Anbar",
  "south": 30.95,
  "west": 38.75,
  "north": 35.15,
  "east": 44.2
 },
 {
  "id": "baghdad",
  "ku": "بەغدا",
  "ar": "بغداد",
  "en": "Baghdad",
  "south": 32.85,
  "west": 43.95,
  "north": 33.7,
  "east": 44.85
 },
 {
  "id": "wasit",
  "ku": "واسیت",
  "ar": "واسط",
  "en": "Wasit",
  "south": 32.05,
  "west": 44.4,
  "north": 33.45,
  "east": 46.7
 },
 {
  "id": "babil",
  "ku": "بابل",
  "ar": "بابل",
  "en": "Babil",
  "south": 32.1,
  "west": 44.05,
  "north": 33.1,
  "east": 45.1
 },
 {
  "id": "karbala",
  "ku": "کەربەلا",
  "ar": "كربلاء",
  "en": "Karbala",
  "south": 32.2,
  "west": 42.85,
  "north": 33.0,
  "east": 44.4
 },
 {
  "id": "najaf",
  "ku": "نەجەف",
  "ar": "النجف",
  "en": "Najaf",
  "south": 29.8,
  "west": 42.1,
  "north": 32.45,
  "east": 44.8
 },
 {
  "id": "qadisiyah",
  "ku": "قادسیە / دیوانیە",
  "ar": "القادسية / الديوانية",
  "en": "Qadisiyah / Diwaniyah",
  "south": 31.4,
  "west": 44.4,
  "north": 32.55,
  "east": 45.7
 },
 {
  "id": "muthanna",
  "ku": "موسەننا / سەماوە",
  "ar": "المثنى / السماوة",
  "en": "Muthanna / Samawah",
  "south": 29.05,
  "west": 43.3,
  "north": 31.75,
  "east": 46.65
 },
 {
  "id": "dhiqar",
  "ku": "زیقار / ناسریە",
  "ar": "ذي قار / الناصرية",
  "en": "Dhi Qar / Nasiriyah",
  "south": 30.4,
  "west": 45.4,
  "north": 32.1,
  "east": 47.15
 },
 {
  "id": "maysan",
  "ku": "میسان / عەمارە",
  "ar": "ميسان / العمارة",
  "en": "Maysan / Amarah",
  "south": 31.05,
  "west": 46.25,
  "north": 32.75,
  "east": 47.85
 },
 {
  "id": "basra",
  "ku": "بەسرە",
  "ar": "البصرة",
  "en": "Basra",
  "south": 29.05,
  "west": 46.75,
  "north": 31.3,
  "east": 48.65
 }
]



def cells(p, step):
    """The same areas as the app's MapIndex.cells (s, w, n, e each)."""
    st = max(step, 0.01)
    rows = max(1, math.ceil((p["north"] - p["south"]) / st - 1e-9))
    cols = max(1, math.ceil((p["east"] - p["west"]) / st - 1e-9))
    d_lat = (p["north"] - p["south"]) / rows
    d_lon = (p["east"] - p["west"]) / cols
    return [[p["south"] + r * d_lat, p["west"] + k * d_lon, p["south"] + (r + 1) * d_lat, p["west"] + (k + 1) * d_lon]
            for r in range(rows) for k in range(cols)]


def box_hits(c, s, w, n, e):
    return not (e < c[1] or w > c[3] or n < c[0] or s > c[2])


class Collect(osmium.SimpleHandler):
    """One pass over the province: roads (with their points), named places, bumps and checkpoints."""

    def __init__(self, rc, nc):
        super().__init__()
        self.rc, self.nc = rc, nc
        self.roads = [[] for _ in rc]
        self.names = [[] for _ in nc]
        self.hazards = []
        self.way_centers = {}
        # every roundabout of the province in full (junction=roundabout / circular ways, mini roundabout points):
        # the app draws them as circles from zoom 12, above the roads (the tiles have no roundabout of their own)
        self.roundabouts = []

    def node(self, n):
        t = {k: v for k, v in n.tags}
        if not t:
            return
        lat, lon = n.location.lat, n.location.lon
        # a roundabout mapped as one point: highway=mini_roundabout, or junction=roundabout / circular on the node
        if t.get("highway") == "mini_roundabout" or t.get("junction") in ("roundabout", "circular"):
            self.roundabouts.append({"type": "node", "id": n.id, "lat": round(lat, 7), "lon": round(lon, 7), "tags": t})
        if "traffic_calming" in t or t.get("barrier") == "checkpoint" or t.get("military") == "checkpoint" or t.get("police") == "checkpoint":
            self.hazards.append({"type": "node", "id": n.id, "lat": round(lat, 7), "lon": round(lon, 7), "tags": t})
        if "name" in t and any(k in t for k in NAME_KEYS):
            el = {"type": "node", "id": n.id, "lat": round(lat, 7), "lon": round(lon, 7), "tags": t}
            for i, c in enumerate(self.nc):
                if c[0] <= lat <= c[2] and c[1] <= lon <= c[3]:
                    self.names[i].append(el)
                    break

    def way(self, w):
        t = {k: v for k, v in w.tags}
        hw = t.get("highway")
        named = "name" in t and any(k in t for k in NAME_KEYS)
        if hw not in ROAD_TYPES and not named and t.get("junction") not in ("roundabout", "circular"):
            return
        pts = []
        for nd in w.nodes:
            if nd.location.valid():
                pts.append((nd.ref, nd.location.lat, nd.location.lon))
            else:
                pts.append((nd.ref, None, None))
        ok = [p for p in pts if p[1] is not None]
        if not ok:
            return
        s = min(p[1] for p in ok); n_ = max(p[1] for p in ok)
        w_ = min(p[2] for p in ok); e = max(p[2] for p in ok)
        # every roundabout way in full, whatever its road class (also one without a highway type of the road list)
        if t.get("junction") in ("roundabout", "circular") and len(ok) >= 2:
            self.roundabouts.append({"type": "way", "id": w.id, "nodes": [p[0] for p in pts],
                                     "geometry": [None if p[1] is None else {"lat": round(p[1], 7), "lon": round(p[2], 7)} for p in pts], "tags": t})
        if hw in ROAD_TYPES and len(pts) >= 2:
            el = {"type": "way", "id": w.id, "nodes": [p[0] for p in pts],
                  "geometry": [None if p[1] is None else {"lat": round(p[1], 7), "lon": round(p[2], 7)} for p in pts], "tags": t}
            # like Overpass: a way is in every area its line touches (a segment's box is enough)
            hit = set()
            for (a, b) in zip(ok, ok[1:]):
                ss, nn = min(a[1], b[1]), max(a[1], b[1]); ww, ee = min(a[2], b[2]), max(a[2], b[2])
                for i, c in enumerate(self.rc):
                    if i not in hit and box_hits(c, ss, ww, nn, ee):
                        hit.add(i)
            if len(ok) == 1:
                hit = {i for i, c in enumerate(self.rc) if box_hits(c, ok[0][1], ok[0][2], ok[0][1], ok[0][2])}
            for i in hit:
                self.roads[i].append(el)

        if named:
            lat, lon = (s + n_) / 2, (w_ + e) / 2  # Overpass "out center": the middle of the way's box
            el = {"type": "way", "id": w.id, "center": {"lat": round(lat, 7), "lon": round(lon, 7)}, "tags": t}
            for i, c in enumerate(self.nc):
                if c[0] <= lat <= c[2] and c[1] <= lon <= c[3]:
                    self.names[i].append(el)
                    break


def answer(elements):
    return json.dumps({"version": 0.6, "generator": "renima-maps", "elements": elements}, ensure_ascii=False, separators=(",", ":"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def build_one(p, args, version):
    t0 = time.time()
    work = os.path.join(args.work, p["id"])
    os.makedirs(work, exist_ok=True)
    bbox = f'{p["west"]},{p["south"]},{p["east"]},{p["north"]}'
    pbf = os.path.join(work, f'{p["id"]}.osm.pbf')
    if args.pbf and not args.no_extract:
        run(["osmium", "extract", "--overwrite", "-s", "smart", "-b", bbox, args.pbf, "-o", pbf])
    tiles = os.path.join(work, "tiles.pmtiles")
    if args.planetiler:
        run(["java", f"-Xmx{args.memory}", "-jar", args.planetiler, f"--osm-path={pbf}", f"--output={tiles}", "--force",
             f"--bounds={bbox}", "--maxzoom=14", "--download", f"--download-dir={args.sources}",
             "--languages=ckb,ku,ar,en,fa,tr", "--nodemap-type=sparsearray", "--storage=ram",
             # roundabouts (and every other short curve) keep their exact shape at zoom 14 (no simplifying there)
             "--simplify-tolerance-at-max-zoom=0"])
    rc, nc = cells(p, ROAD_STEP), cells(p, NAME_STEP)
    h = Collect(rc, nc)
    h.apply_file(pbf if os.path.exists(pbf) else args.pbf, locations=True, idx="flex_mem")
    out = os.path.join(args.out, f'{p["id"]}-{version}.zip')
    os.makedirs(args.out, exist_ok=True)
    info = {"format": FORMAT, "id": p["id"], "version": version, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": args.source_note, "bbox": [p["south"], p["west"], p["north"], p["east"]],
            "roadAreas": len(rc), "nameAreas": len(nc), "roads": sum(len(r) for r in h.roads), "names": sum(len(n) for n in h.names),
            "hazards": len(h.hazards), "roundabouts": len(h.roundabouts)}
    with zipfile.ZipFile(out, "w") as z:
        if os.path.exists(tiles):
            z.write(tiles, "tiles.pmtiles", compress_type=zipfile.ZIP_STORED)  # the tiles are compressed already
        for i, r in enumerate(h.roads):
            z.writestr(f"cells/roads_{i}.json", answer(r), compress_type=zipfile.ZIP_DEFLATED)
        for i, n in enumerate(h.names):
            z.writestr(f"cells/names_{i}.json", answer(n), compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("hazards.json", answer(h.hazards), compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("roundabouts.json", answer(h.roundabouts), compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("info.json", json.dumps(info, ensure_ascii=False, indent=1))
    entry = {"file": os.path.basename(out), "size": os.path.getsize(out), "sha256": sha256(out), "built": info["built"],
             "tiles": os.path.exists(tiles), "roads": info["roads"], "names": info["names"], "roundabouts": info["roundabouts"], "minutes": round((time.time() - t0) / 60, 1)}
    print(json.dumps({p["id"]: entry}), flush=True)
    return entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pbf", required=True)
    ap.add_argument("--out", default="dist")
    ap.add_argument("--work", default="work")
    ap.add_argument("--sources", default="data/sources")
    ap.add_argument("--planetiler", default="")
    ap.add_argument("--memory", default="5g")
    ap.add_argument("--only", default="")
    ap.add_argument("--no-extract", action="store_true", help="tests: read --pbf as it is")
    ap.add_argument("--version", default=dt.date.today().strftime("%Y.%m.%d"))
    ap.add_argument("--base-url", default="")
    ap.add_argument("--merge", default="", help="the last manifest: provinces not built now are kept, and each new one remembers its previous file")
    ap.add_argument("--source-note", default="OpenStreetMap contributors, Geofabrik iraq-latest.osm.pbf")
    args = ap.parse_args()
    pj = os.path.join(ROOT, "provinces.json")
    provs = json.load(open(pj, encoding="utf-8")) if os.path.exists(pj) else PROVINCES
    only = [x for x in args.only.split(",") if x.strip()]
    if only:
        provs = [p for p in provs if p["id"] in only]
    man = {"format": FORMAT, "version": args.version, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": args.source_note, "provinces": {}}
    prev = {}
    if args.merge and os.path.exists(args.merge):
        try:
            prev = json.load(open(args.merge, encoding="utf-8")).get("provinces", {})
        except Exception as ex:  # a broken old manifest never stops a build
            print("old manifest not read:", ex)
    man["provinces"].update({k: v for k, v in prev.items()})
    for p in provs:
        e = build_one(p, args, args.version)
        if args.base_url:
            e["url"] = args.base_url.rstrip("/") + "/" + e["file"]
        e["version"] = args.version
        old = prev.get(p["id"])
        if old and old.get("url") and old.get("version") != args.version:
            # the app can go back to this one when the new file is bad
            e["previous"] = {k: old[k] for k in ("version", "url", "size", "sha256", "built") if k in old}
        man["provinces"][p["id"]] = e
    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print("done:", len(man["provinces"]), "provinces")


if __name__ == "__main__":
    sys.exit(main())
