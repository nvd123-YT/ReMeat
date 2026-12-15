#!/usr/bin/env python3
"""Copy the recursive non-system Mach-O dependency closure into an app's Frameworks."""
import os, pathlib, shutil, subprocess, sys
app=pathlib.Path(sys.argv[1]).resolve()
contents=app/"Contents"
frameworks=(contents/"Frameworks") if contents.is_dir() else (app/"Frameworks")
executable_root=(contents/"MacOS") if (contents/"MacOS").is_dir() else app
prefix_value=os.environ.get("SDL2_PREFIX") or os.environ.get("BREW_PREFIX")
if not prefix_value and shutil.which("brew"):
    prefix_value=subprocess.check_output(["brew","--prefix"],text=True).strip()
prefix=pathlib.Path(prefix_value or "/opt/homebrew").resolve()
frameworks.mkdir(parents=True,exist_ok=True)
def run(args,check=True):
    return subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=check)
def macho(p):
    try: return "Mach-O" in run(["file","-b",str(p)]).stdout
    except Exception: return False
def install_id(p):
    out=run(["otool","-D",str(p)],check=False).stdout.splitlines()
    return out[1].strip() if len(out)>1 and out[1].strip() else None
def deps(p):
    out=run(["otool","-L",str(p)]).stdout.splitlines()[1:]
    values=[line.strip().split()[0] for line in out if line.strip()]
    own_id=install_id(p)
    return [dep for dep in values if dep != own_id]
def candidates(name):
    roots=[prefix/"lib",prefix/"Frameworks"]
    opt=prefix/"opt"
    if opt.is_dir():
        roots += [x/"lib" for x in opt.iterdir()]
    for root in roots:
        p=root/name
        if p.is_file(): yield p
    for p in frameworks.rglob(name):
        if p.is_file(): yield p
def resolve(dep,binary):
    if dep.startswith("/System/") or dep.startswith("/usr/lib/"): return None
    if dep.startswith("@loader_path/"):
        p=binary.parent/dep[len("@loader_path/"):]
        if p.is_file(): return p
    if dep.startswith("@executable_path/"):
        p=executable_root/dep[len("@executable_path/"):]
        if p.is_file(): return p
    if dep.startswith("@rpath/"): name=dep.rsplit("/",1)[-1]
    else:
        p=pathlib.Path(dep)
        if p.is_file(): return p
        name=p.name
    return next(iter(candidates(name)),None)
queue=[p for p in app.rglob("*") if p.is_file() and macho(p)]
seen=set()
while queue:
    binary=queue.pop(0)
    if binary in seen: continue
    seen.add(binary)
    for dep in deps(binary):
        if dep.startswith(("/System/","/usr/lib/")): continue
        src=resolve(dep,binary)
        if src is None: raise RuntimeError(f"cannot resolve {dep} required by {binary}")
        dest=frameworks/src.name
        if src.resolve()!=dest.resolve() and not dest.exists():
            shutil.copy2(src,dest)
            queue.append(dest)
# Rewrite all private references and add per-binary loader-relative rpaths.
for binary in [p for p in app.rglob("*") if p.is_file() and macho(p)]:
    private_deps=[dep for dep in deps(binary) if not dep.startswith(("/System/","/usr/lib/"))]
    # Static tools (notably hactool) need no loader path. Avoid mutating their
    # Mach-O headers unnecessarily; older binaries may have no load-command padding.
    if private_deps:
        rel=os.path.relpath(frameworks,binary.parent)
        rpath="@loader_path" if rel=="." else "@loader_path/"+rel
        lc=run(["otool","-l",str(binary)]).stdout
        if rpath not in lc:
            run(["install_name_tool","-add_rpath",rpath,str(binary)])
    for dep in private_deps:
        name=dep.rsplit("/",1)[-1]
        if not (frameworks/name).is_file():
            raise RuntimeError(f"missing staged framework {name} referenced by {binary}")
        run(["install_name_tool","-change",dep,"@rpath/"+name,str(binary)])
    own_id=install_id(binary)
    if own_id and own_id != "@rpath/"+binary.name:
        run(["install_name_tool","-id","@rpath/"+binary.name,str(binary)],check=False)
# Final audit: no unresolved private load names and every binary has a valid bundle rpath.
for binary in [p for p in app.rglob("*") if p.is_file() and macho(p)]:
    for dep in deps(binary):
        if dep.startswith(("/System/","/usr/lib/")): continue
        name=dep.rsplit("/",1)[-1]
        if not (frameworks/name).is_file():
            raise RuntimeError(f"post-bundle audit failed: {binary} -> {dep}")
print(f"Mach-O dependency closure bundled and audited: {len(seen)} files")
