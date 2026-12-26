#!/usr/bin/env python3
"""Extract a single member from a remote ZIP via HTTP Range requests.

No full download: parses the central directory with partial reads (supports ZIP64),
then fetches only the bytes of the wanted member.

Env:
  URL      signed blob URL of the zip (must honor Range)
  MEMBER   member name to extract (e.g. boot-8gb.img)
  EXPECT   expected uncompressed byte size (int)
Writes MEMBER into CWD and verifies its size.
"""
import os, re, struct, zlib, subprocess, sys

url = os.environ["URL"]
member = os.environ["MEMBER"]
expect = int(os.environ["EXPECT"])


def curl(args):
    return subprocess.run(["curl", "-sS", "--max-time", "300"] + args,
                          capture_output=True).stdout


def hr(s, e):
    return curl(["-H", f"Range: bytes={s}-{e}", url])


head = curl(["-i", "-H", "Range: bytes=0-0", url]).decode("latin1")
m = re.search(r"content-range:\s*bytes\s*0-0/(\d+)", head, re.I)
if not m:
    print("no content-range (server ignored Range?)", file=sys.stderr)
    print(head[:500], file=sys.stderr)
    sys.exit(2)
total = int(m.group(1))
print("zip total", total)

tail = min(100000, total)
data = hr(total - tail, total - 1)
i = data.rfind(b"PK\x05\x06")
if i < 0:
    print("EOCD not found", file=sys.stderr)
    sys.exit(2)
e = data[i:i + 22]
cdsz = struct.unpack("<I", e[12:16])[0]
cdoff = struct.unpack("<I", e[16:20])[0]
if cdsz == 0xFFFFFFFF or cdoff == 0xFFFFFFFF:
    loc = data.rfind(b"PK\x06\x07", 0, i)
    z64off = struct.unpack("<Q", data[loc + 8:loc + 16])[0]
    z = hr(z64off, z64off + 55)
    cdsz = struct.unpack("<Q", z[40:48])[0]
    cdoff = struct.unpack("<Q", z[48:56])[0]

cd = hr(cdoff, cdoff + cdsz - 1)
p = 0
found = False
while p + 46 <= len(cd) and cd[p:p + 4] == b"PK\x01\x02":
    method = struct.unpack("<H", cd[p + 10:p + 12])[0]
    csize = struct.unpack("<I", cd[p + 20:p + 24])[0]
    usize = struct.unpack("<I", cd[p + 24:p + 28])[0]
    nl = struct.unpack("<H", cd[p + 28:p + 30])[0]
    el = struct.unpack("<H", cd[p + 30:p + 32])[0]
    cl = struct.unpack("<H", cd[p + 32:p + 34])[0]
    lho = struct.unpack("<I", cd[p + 42:p + 46])[0]
    nm = cd[p + 46:p + 46 + nl].decode("utf-8", "replace")
    extra = cd[p + 46 + nl:p + 46 + nl + el]
    if 0xFFFFFFFF in (usize, csize, lho):
        q = 0
        while q + 4 <= len(extra):
            hid, ds = struct.unpack("<HH", extra[q:q + 4])
            if hid == 1:
                v = extra[q + 4:q + 4 + ds]
                k = 0
                if usize == 0xFFFFFFFF:
                    usize = struct.unpack("<Q", v[k:k + 8])[0]; k += 8
                if csize == 0xFFFFFFFF:
                    csize = struct.unpack("<Q", v[k:k + 8])[0]; k += 8
                if lho == 0xFFFFFFFF:
                    lho = struct.unpack("<Q", v[k:k + 8])[0]; k += 8
                break
            q += 4 + ds
    if nm == member:
        lh = hr(lho, lho + 200)
        a = struct.unpack("<H", lh[26:28])[0]
        b = struct.unpack("<H", lh[28:30])[0]
        dstart = lho + 30 + a + b
        raw = hr(dstart, dstart + csize - 1)
        if method == 8:
            raw = zlib.decompress(raw, -15)
        d = os.path.dirname(member)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(member, "wb") as f:
            f.write(raw)
        print("wrote", member, len(raw), "method", method)
        found = True
        break
    p += 46 + nl + el + cl

if not found:
    print("member not found:", member, file=sys.stderr)
    sys.exit(3)

sz = os.path.getsize(member)
if sz != expect:
    print("size mismatch", sz, "!=", expect, file=sys.stderr)
    sys.exit(4)
print("OK size", sz)
