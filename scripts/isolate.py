#!/usr/bin/env python3
"""Build isolated scan copies from git-tracked files only.

src copy: tracked regular .go files + root go.mod/go.sum (Semgrep, Trivy, Gitleaks).
go copy:  src copy + empty stand-ins for tracked go:embed resources (gosec, govulncheck).
"""
import argparse, fnmatch, json, os, re, shutil, stat, subprocess, sys

EXCLUDED = {".claude", "node_modules", "vendor", ".git", ".doc", ".idea", ".vscode", "dist", "build"}
EMBED = re.compile(r"^\s*//go:embed\s+(.+)$")


def tracked(repo):
    raw = subprocess.run(["git", "-C", repo, "ls-files", "--stage", "-z"], capture_output=True, check=True).stdout
    out = []
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        if meta.split()[0] not in (b"100644", b"100755"):
            continue
        path = path.decode()
        if EXCLUDED & set(path.split("/")[:-1]):
            continue
        out.append(path)
    nested = sorted({os.path.dirname(p) for p in out if p.endswith("/go.mod")})
    return [p for p in out if not any(p.startswith(n + "/") for n in nested)], nested


def copy(repo, root, paths):
    n = 0
    for p in paths:
        src = os.path.join(repo, p)
        try:
            st = os.lstat(src)
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        dst = os.path.join(root, p)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        n += 1
    return n


def patterns(line):
    for tok in re.findall(r'"[^"]*"|`[^`]*`|\S+', line):
        tok = tok.strip('"`')
        yield tok.removeprefix("all:")


def stubs(repo, root, go_files, files):
    others = [f for f in files if not f.endswith(".go")]
    made = 0
    for p in go_files:
        pkg = os.path.dirname(p)
        with open(os.path.join(repo, p), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = EMBED.match(line)
                if not m:
                    continue
                for pat in patterns(m.group(1)):
                    full = os.path.normpath(os.path.join(pkg, pat)) if pkg else os.path.normpath(pat)
                    for f in others:
                        if not (fnmatch.fnmatchcase(f, full) or f.startswith(full + "/")):
                            continue
                        dst = os.path.join(root, f)
                        if os.path.exists(dst):
                            continue
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        open(dst, "w").close()
                        made += 1
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("src_copy")
    ap.add_argument("go_copy")
    a = ap.parse_args()
    repo = os.path.realpath(a.repo)
    for d in (a.src_copy, a.go_copy):
        if os.path.realpath(d).startswith(repo + os.sep):
            sys.exit(f"[Invalid] {d}: copy must be outside the repo")
    files, nested = tracked(repo)
    selected = [p for p in files if p.endswith(".go") or p in ("go.mod", "go.sum")]
    if "go.mod" not in selected:
        sys.exit(f"[Not found] {repo}/go.mod: tracked root go.mod is required")
    for d in (a.src_copy, a.go_copy):
        shutil.rmtree(d, ignore_errors=True)
        copied = copy(repo, d, selected)
    made = stubs(repo, a.go_copy, [p for p in selected if p.endswith(".go")], files)
    print(json.dumps({"copied": copied, "embed_stubs": made, "nested_modules": nested}, ensure_ascii=False))


main()
