#!/usr/bin/env python3
"""Bundle and audit MinGW PE import dependencies for the Windows game archive."""
import os, pathlib, shutil, subprocess, sys
root=pathlib.Path(sys.argv[1]).resolve()
gcc=os.environ.get("MINGW_CC","x86_64-w64-mingw32-gcc")
objdump=os.environ.get("MINGW_OBJDUMP","x86_64-w64-mingw32-objdump")
if not shutil.which(gcc) or not shutil.which(objdump):
    raise SystemExit("MinGW gcc and objdump are required for the Windows dependency audit")
system={"kernel32.dll","user32.dll","gdi32.dll","advapi32.dll","shell32.dll","ole32.dll","oleaut32.dll","comdlg32.dll","winmm.dll","ws2_32.dll","version.dll","setupapi.dll","crypt32.dll","bcrypt.dll","d3d11.dll","dxgi.dll","dxguid.dll","ntdll.dll","ucrtbase.dll","secur32.dll","wintrust.dll","imm32.dll","shlwapi.dll","rpcrt4.dll","msvcrt.dll","mf.dll","mfplat.dll","mfreadwrite.dll","mfuuid.dll","mfcore.dll","mfplay.dll","mfmediaengine.dll","mfperfhelper.dll","propsys.dll","evr.dll","strmiids.dll","wmcodecdspuuid.dll","avrt.dll","mmdevapi.dll","dxva2.dll","d3dcompiler_47.dll","xaudio2_8.dll","opengl32.dll","glu32.dll","d3d9.dll","d3d10.dll","d3d10_1.dll","d3d10core.dll","d3dcompiler_43.dll","d3d12.dll","d3d12core.dll","dxcore.dll"}
def imports(p):
    out=subprocess.check_output([objdump,"-p",str(p)],text=True,errors="replace")
    return [line.split("DLL Name:",1)[1].strip() for line in out.splitlines() if "DLL Name:" in line]
def locate(name):
    result=subprocess.check_output([gcc,"-print-file-name="+name],text=True).strip()
    if result != name and pathlib.Path(result).is_file(): return pathlib.Path(result).resolve()
    for base in os.environ.get("PATH","").split(os.pathsep):
        p=pathlib.Path(base)/name
        if p.is_file(): return p.resolve()
    return None
queue=[p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in (".exe",".dll")]
seen=set()
missing=[]
while queue:
    binary=queue.pop(0).resolve()
    if binary in seen: continue
    seen.add(binary)
    fmt=subprocess.check_output([objdump,"-f",str(binary)],text=True,errors="replace")
    if "i386:x86-64" not in fmt: raise RuntimeError(f"unexpected PE architecture in {binary}: {fmt}")
    for dep in imports(binary):
        low=dep.lower()
        if low in system or low.startswith(("api-ms-win-","ext-ms-win-")): continue
        staged=next((p for p in root.rglob("*") if p.is_file() and p.name.lower()==low),None)
        if staged:
            if staged.suffix.lower()==".dll": queue.append(staged)
            continue
        src=locate(dep)
        if not src:
            missing.append(f"{dep} imported by {binary}")
            continue
        dest=root/dep
        shutil.copy2(src,dest)
        queue.append(dest)
if missing:
    raise RuntimeError("unbundled Windows dependencies:\\n  " + "\\n  ".join(sorted(set(missing))))
print(f"PE dependency closure audited: {len(seen)} files")
