#!/usr/bin/env python3
"""Bundle non-glibc ELF runtime dependencies recursively and audit the staged tree."""
import os, pathlib, re, shutil, subprocess, sys
root = pathlib.Path(sys.argv[1]).resolve()
libdir = root / "lib"
libdir.mkdir(exist_ok=True)
system = ("libc.so", "libm.so", "libpthread.so", "libdl.so", "librt.so",
          "libresolv.so", "libutil.so", "ld-linux", "linux-vdso", "libnss_")
def is_elf(p):
    try: return p.is_file() and p.open("rb").read(4) == b"\x7fELF"
    except OSError: return False
def needed(p):
    r = subprocess.run(["ldd", str(p)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode and "not a dynamic executable" not in r.stdout:
        raise RuntimeError(f"ldd failed for {p}:\n{r.stdout}")
    if "not found" in r.stdout: raise RuntimeError(f"unresolved dependency in {p}:\n{r.stdout}")
    found=[]
    for line in r.stdout.splitlines():
        m=re.search(r"=>\s+(/[^\s]+)", line)
        if not m: m=re.match(r"\s*(/[^\s]+)", line)
        if m:
            src=pathlib.Path(m.group(1)).resolve()
            requested=line.strip().split()[0]
            name=os.path.basename(requested)
            if not name.startswith(system): found.append((name,src))
    return found
queue=[p for p in root.rglob("*") if is_elf(p)]
seen=set()
while queue:
    binary=queue.pop(0).resolve()
    if binary in seen: continue
    seen.add(binary)
    for name,src in needed(binary):
        if not src.exists(): raise RuntimeError(f"dependency path missing: {name} -> {src}")
        dest=libdir/name
        if not dest.exists():
            shutil.copy2(src,dest)
            queue.append(dest)
for p in [x for x in root.rglob("*") if is_elf(x)]:
    rel=os.path.relpath(libdir,p.parent)
    rpath="$ORIGIN" if rel=="." else "$ORIGIN/"+rel
    subprocess.run(["patchelf","--set-rpath",rpath,str(p)],check=True)
# Re-run ldd after relocation for every ELF object, including each copied .so.
for p in [x for x in root.rglob("*") if is_elf(x)]:
    out=subprocess.run(["ldd",str(p)],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if out.returncode or "not found" in out.stdout:
        raise RuntimeError(f"post-bundle dependency audit failed for {p}:\n{out.stdout}")
print(f"ELF dependency closure bundled and audited: {len(seen)} ELF files")
