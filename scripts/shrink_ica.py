#!/usr/bin/env python3
"""Shrink SCE's "ICA - Circuit Segments" shapefile into one small CSV for Pop Rocks.

Usage:  python3 shrink_ica.py [folder]   (no folder: searches ~/Downloads)

Writes ica_small_1.csv (and _2, _3 if needed, each under 25 MB) next to the shapefile: one row per line segment with its
midpoint (lon, lat) and the circuit and load capacity columns. Plain Python,
nothing to install.
"""

import csv, glob, os, struct, sys

KEEP_WORDS = ("ICA_", "UNIFORM", "MOST_LIMIT", "CIRCUIT_NA", "PHASE", "CIRCUIT_VO", "SUBSTATION", "SUBSTATI_1")


def dbf_rows(path):
    with open(path, "rb") as f:
        head = f.read(32)
        n, hlen, rlen = struct.unpack("<IHH", head[4:12])
        fields = []
        while True:
            d = f.read(32)
            if not d or d[0] == 0x0D:
                break
            name = d[:11].split(b"\x00")[0].decode("latin-1")
            fields.append((name, chr(d[11]), d[16]))
        f.seek(hlen)
        yield [x[0] for x in fields]
        for _ in range(n):
            rec = f.read(rlen)
            if not rec:
                break
            pos, out = 1, []
            for _, _, size in fields:
                out.append(rec[pos : pos + size].decode("utf-8", "replace").strip())
                pos += size
            yield out


def shp_midpoints(path):
    with open(path, "rb") as f:
        f.seek(100)
        while True:
            h = f.read(8)
            if len(h) < 8:
                break
            clen = struct.unpack(">i", h[4:])[0] * 2
            body = f.read(clen)
            stype = struct.unpack("<i", body[:4])[0]
            if stype == 0 or len(body) < 44:
                yield None
                continue
            nparts, npts = struct.unpack("<ii", body[36:44])
            start = 44 + 4 * nparts
            mid = npts // 2
            x, y = struct.unpack("<2d", body[start + 16 * mid : start + 16 * mid + 16])
            yield (x, y)


def main():
    if len(sys.argv) > 1:
        folder = os.path.expanduser(sys.argv[1])
        found = glob.glob(os.path.join(folder, "*.shp"))
    else:
        # With no folder given, look anywhere under Downloads for the SCE file.
        found = glob.glob(os.path.expanduser("~/Downloads/**/*Circuit_Segments*.shp"), recursive=True)
        found = [f for f in found if "Non-3" not in f] or found
    if not found:
        sys.exit("Couldn't find the ICA .shp file. Pass its folder: python3 shrink_ica.py /path/to/folder")
    shp = found[0]
    folder = os.path.dirname(shp)
    print("Reading", shp)
    dbf = shp[:-4] + ".dbf"
    rows = dbf_rows(dbf)
    names = next(rows)
    keep = [i for i, n in enumerate(names) if any(w in n.upper() for w in KEEP_WORDS)]
    header = ["lon", "lat"] + [names[i] for i in keep]
    seen, lines = set(), []
    for pt, row in zip(shp_midpoints(shp), rows):
        if pt is None:
            continue
        # Round to about 100 m and drop repeats, so short stretches of one circuit collapse.
        line = [round(pt[0], 3), round(pt[1], 3)] + [row[i] for i in keep]
        key = tuple(line)
        if key in seen:
            continue
        seen.add(key)
        lines.append(line)
    count = len(lines)
    # Split into parts under 25 MB so each one can be attached.
    part, size, outs, fo, w = 0, 0, [], None, None
    for line in lines:
        if w is None or size > 25e6:
            if fo:
                fo.close()
            part += 1
            out = os.path.join(folder, f"ica_small_{part}.csv")
            outs.append(out)
            fo = open(out, "w", newline="")
            w = csv.writer(fo)
            w.writerow(header)
            size = 0
        w.writerow(line)
        size += sum(len(str(v)) + 1 for v in line)
    if fo:
        fo.close()
    out = ", ".join(os.path.basename(o) for o in outs)
    with open(os.path.join(folder, "ica_fields.txt"), "w") as ff:
        ff.write("\n".join(names))
    print(f"Done: {count} rows, {len(keep)} columns -> {out}")
    print("Also wrote ica_fields.txt with every column name.")


if __name__ == "__main__":
    main()
