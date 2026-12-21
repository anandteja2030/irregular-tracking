#!/usr/bin/env python3
"""Resolve LibreOffice AppImage shared-library deps into /tmp/sysroot without root."""
import gzip, os, sys, subprocess, urllib.request

ARCHIVE = "http://archive.ubuntu.com/ubuntu"
SYSROOT = "/tmp/sysroot"
LIBDIRS = [f"{SYSROOT}/usr/lib/x86_64-linux-gnu", f"{SYSROOT}/lib/x86_64-linux-gnu",
           f"{SYSROOT}/usr/lib", f"{SYSROOT}/lib"]
LO_PROG = "/tmp/squashfs-root/opt/libreoffice26.2/program"
IDX = "/tmp/idx"
os.makedirs(IDX, exist_ok=True)


def fetch(url, path=None):
    tmp = path or ("/tmp/dl/" + os.path.basename(url))
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    if os.path.exists(tmp) and os.path.getsize(tmp) > 0:
        return tmp
    with urllib.request.urlopen(url, timeout=180) as r, open(tmp, "wb") as f:
        f.write(r.read())
    return tmp


def packages_map():
    m = {}
    for comp in ("main", "universe"):
        for dist in ("noble", "noble-updates"):
            url = f"{ARCHIVE}/dists/{dist}/{comp}/binary-amd64/Packages.gz"
            try:
                p = fetch(url, f"{IDX}/{dist}-{comp}-Packages.gz")
            except Exception as e:
                print("skip", url, e); continue
            cur = {}
            with gzip.open(p, "rt", errors="replace") as f:
                for line in f:
                    if line.startswith("Package: "):
                        cur = {"Package": line.split(": ", 1)[1].strip()}
                    elif line.startswith("Filename: "):
                        cur["Filename"] = line.split(": ", 1)[1].strip()
                    elif line.strip() == "" and cur.get("Filename"):
                        m.setdefault(cur["Package"], cur["Filename"]); cur = {}
    print(f"[i] {len(m)} packages indexed")
    return m


def contents_map(names):
    want = set(names)
    found = {}
    for f in ("/tmp/noble-Contents.gz", "/tmp/noble-updates-Contents.gz"):
        with gzip.open(f, "rt", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split()
                if len(parts) < 2:
                    continue
                base = os.path.basename(parts[0])
                if base in want and base not in found:
                    found[base] = parts[-1].split("/")[-1]
        if len(found) == len(want):
            break
    return found


def missing_sonames():
    bins = [f"{LO_PROG}/soffice.bin"]
    for root, _, files in os.walk(LO_PROG):
        for fn in files:
            if fn.endswith(".so") or ".so." in fn:
                bins.append(os.path.join(root, fn))
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = ":".join([LO_PROG] + LIBDIRS + [env.get("LD_LIBRARY_PATH", "")])
    miss = set()
    for b in bins:
        try:
            out = subprocess.run(["ldd", b], capture_output=True, text=True, env=env, timeout=60).stdout
        except Exception:
            continue
        for line in out.splitlines():
            if "not found" in line:
                miss.add(line.split("=>")[0].strip())
    return miss


def main():
    pkgmap = packages_map()
    for rnd in range(1, 7):
        miss = missing_sonames()
        print(f"[round {rnd}] missing: {len(miss)} {sorted(miss)[:8]}", flush=True)
        if not miss:
            print("[ok] no missing libs"); return 0
        cmap = contents_map(miss)
        unresolved = [m for m in miss if m not in cmap]
        if unresolved:
            print("[!] unresolved in Contents:", unresolved, flush=True)
        new = 0
        for soname, pkg in sorted(cmap.items()):
            fn = pkgmap.get(pkg)
            if not fn:
                print(f"[!] no Packages entry for {pkg} ({soname})", flush=True); continue
            dest = "/tmp/debs/" + os.path.basename(fn)
            if os.path.exists(dest):
                continue
            try:
                fetch(f"{ARCHIVE}/{fn}", dest)
                subprocess.run(["dpkg-deb", "-x", dest, SYSROOT], check=True)
                new += 1
                print(f"[+] {pkg}: {os.path.basename(fn)}", flush=True)
            except Exception as e:
                print(f"[!] {pkg} failed: {e}", flush=True)
        if new == 0:
            print("[stop] no progress"); return 1
    return 0


sys.exit(main())
