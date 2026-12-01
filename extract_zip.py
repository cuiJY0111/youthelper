# -*- coding: utf-8 -*-
import zipfile, os, sys

SRC = r"C:\Users\Work\Desktop\youtiwang\优题助手.zip"
DST = r"C:\Users\Work\Desktop\youtiwang\优题助手_src"

if os.path.isdir(DST):
    print("DST already exists, aborting")
    sys.exit(1)

os.makedirs(DST, exist_ok=True)
z = zipfile.ZipFile(SRC)
fixed = 0
BAD = '<>:"|?*'
for info in z.infolist():
    raw = info.filename
    if info.flag_bits & 0x800:
        name = raw
    else:
        b = raw.encode("cp437")
        try:
            name = b.decode("utf-8"); fixed += 1
        except UnicodeDecodeError:
            name = b.decode("gbk", "replace")
    parts = [ "".join("_" if c in BAD else c for c in seg) for seg in name.split("/") ]
    name = "/".join(parts)
    target = os.path.join(DST, *parts)
    if info.is_dir():
        os.makedirs(target, exist_ok=True)
    else:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as f:
            f.write(z.read(info))
print("extracted, name-fixed entries:", fixed)
