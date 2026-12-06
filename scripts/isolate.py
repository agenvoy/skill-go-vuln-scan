#!/usr/bin/env python3
"""Build isolated scan copies from git-tracked files only.

src copy: all tracked regular files outside excluded dirs and nested modules (Semgrep, Trivy, Gitleaks).
go copy:  tracked Go/CGO/assembly files + root go.mod/go.sum + empty stand-ins for go:embed resources (gosec, govulncheck).
"""
import argparse, fnmatch, json, os, re, shutil, stat, subprocess, sys

EXCLUDED = {".claude", "node_modules", "vendor", ".git", ".doc", ".idea", ".vscode", "dist", "build"}
GO_EXTS = (".go", ".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".s", ".S", ".syso")
EMBED = re.compile(r"^\s*//go:embed\s+(.+)$")
REPLACE_ARROW = re.compile(r"=>\s*(\S+)")


def tracked(repo):
    raw = subprocess.run(["git", "-C", repo, "ls-files", "--stage", "-z"], capture_output=True, check=True).stdout
    all_files = []
    kept = []
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        if meta.split()[0] not in (b"100644", b"100755"):
            continue
        path = path.decode("utf-8", errors="replace")
        all_files.append(path)
        if EXCLUDED & set(path.split("/")[:-1]):
            continue
        kept.append(path)
    nested = sorted({os.path.dirname(p) for p in kept if p.endswith("/go.mod")})
    kept = [p for p in kept if not any(p.startswith(n + "/") for n in nested)]
    all_files = [p for p in all_files if not any(p.startswith(n + "/") for n in nested)]
    return kept, all_files, nested


def find_local_replaces(gomod_path):
    replaces = []
    in_block = False
    try:
        with open(gomod_path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.split("//", 1)[0].strip()
                if not line:
                    continue
                if line.startswith("replace") and "(" in line:
                    in_block = True
                    continue
                if in_block and line.startswith(")"):
                    in_block = False
                    continue
                if in_block or line.startswith("replace "):
                    m = REPLACE_ARROW.search(line)
                    if m:
                        target = m.group(1).strip('"')
                        if target.startswith((".", "/")):
                            replaces.append(target)
    except OSError:
        pass
    return replaces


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


def stubs(repo, root, go_files, all_files):
    others = [f for f in all_files if not f.endswith(GO_EXTS)]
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
                        if full != "." and not (fnmatch.fnmatchcase(f, full) or f.startswith(full + "/")):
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
    src_real = os.path.realpath(a.src_copy)
    go_real = os.path.realpath(a.go_copy)
    for d, r in ((a.src_copy, src_real), (a.go_copy, go_real)):
        if r == repo or r.startswith(repo + os.sep):
            sys.exit(f"[Invalid] {d}: copy must be outside the repo")
    if src_real == go_real or src_real.startswith(go_real + os.sep) or go_real.startswith(src_real + os.sep):
        sys.exit("[Invalid] src_copy and go_copy must be distinct, non-nested directories")
    files, all_files, nested = tracked(repo)
    go_selected = [p for p in files if p.endswith(GO_EXTS) or p in ("go.mod", "go.sum")]
    if "go.mod" not in go_selected:
        sys.exit(f"[Not found] {repo}/go.mod: tracked root go.mod is required")
    local_replaces = find_local_replaces(os.path.join(repo, "go.mod"))
    if local_replaces:
        print(f"WARN go.mod has local replace directives: {local_replaces}", file=sys.stderr)
    shutil.rmtree(a.src_copy, ignore_errors=True)
    src_copied = copy(repo, a.src_copy, files)
    shutil.rmtree(a.go_copy, ignore_errors=True)
    go_copied = copy(repo, a.go_copy, go_selected)
    made = stubs(repo, a.go_copy, [p for p in go_selected if p.endswith(".go")], all_files)
    print(json.dumps({
        "copied": src_copied,
        "go_copied": go_copied,
        "embed_stubs": made,
        "nested_modules": nested,
        "local_replaces": local_replaces,
    }, ensure_ascii=False))


main()
