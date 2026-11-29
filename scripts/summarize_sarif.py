#!/usr/bin/env python3
"""Summarize SARIF files in a directory; optional diff against a baseline dir."""
import argparse, glob, hashlib, json, os, re, subprocess, sys

ORDER = ["Critical", "High", "Medium", "Low"]
LEVEL = {"error": "High", "warning": "Medium", "note": "Low", "none": "Low"}


def sev(rule, result):
    props = {**(rule or {}).get("properties", {}), **result.get("properties", {})}
    try:
        s = float(props.get("security-severity"))
        return ("Critical" if s >= 9 else "High" if s >= 7 else "Medium" if s >= 4 else "Low"), False
    except (TypeError, ValueError):
        pass
    lv = result.get("level") or (rule or {}).get("defaultConfiguration", {}).get("level", "warning")
    return LEVEL.get(lv, "Medium"), True


def rel(path, root):
    if path.startswith("file://"):
        path = path[7:]
    if os.path.isabs(path):
        path = os.path.relpath(path, root)
    return path


def ignored(paths, root):
    if not root or not paths:
        return set()
    r = subprocess.run(["git", "-C", root, "check-ignore", "--stdin"], input="\n".join(paths),
                       capture_output=True, text=True)
    if r.returncode not in (0, 1):
        print(f"WARN git check-ignore: {r.stderr.strip()}", file=sys.stderr)
        return set()
    return set(r.stdout.split("\n")) - {""}


def source_line(root, path, line):
    if not root or not path or line <= 0:
        return ""
    try:
        with open(os.path.join(root, path), encoding="utf-8", errors="replace") as fh:
            for i, text in enumerate(fh, 1):
                if i == line:
                    return text
    except OSError:
        pass
    return ""


def fingerprint(res, region, root, path, line):
    for v in (res.get("partialFingerprints") or {}).values():
        if isinstance(v, str) and v and "login" not in v:
            return "fp:" + v
    text = (region.get("snippet") or {}).get("text") or source_line(root, path, line)
    text = re.sub(r"\s+", "", text)
    if text:
        return "code:" + hashlib.sha256(text.encode()).hexdigest()[:16]
    return f"line:{line}"


def load(d, root, unreadable=None):
    items = {}
    seen = {}
    for f in sorted(glob.glob(os.path.join(d, "*.sarif"))):
        tool = os.path.basename(f)[:-6]
        try:
            with open(f) as fh:
                data = json.load(fh)
        except Exception as e:
            print(f"WARN {f}: unreadable ({e})", file=sys.stderr)
            if unreadable is not None:
                unreadable.append({"tool": tool, "file": os.path.basename(f), "error": str(e)})
            continue
        for run in data.get("runs", []):
            rules = {r.get("id"): r for r in run.get("tool", {}).get("driver", {}).get("rules", [])}
            for res in run.get("results") or []:
                rid = res.get("ruleId", "?")
                loc = (res.get("locations") or [{}])[0].get("physicalLocation", {})
                path = loc.get("artifactLocation", {}).get("uri", "")
                if root and path:
                    path = rel(path, root)
                region = loc.get("region", {})
                line = region.get("startLine", 0)
                s, est = sev(rules.get(rid), res)
                fp = fingerprint(res, region, root, path, line)
                base = (rid, path, fp)
                if (base, line) not in seen:
                    n = sum(1 for (b, _) in seen if b == base)
                    seen[(base, line)] = (rid, path, fp, n)
                key = seen[(base, line)]
                e = items.setdefault(key, {"tools": set(), "sev": s, "est": est, "line": line})
                e["tools"].add(tool)
    skip = ignored(sorted({k[1] for k in items if k[1]}), root)
    dropped = {k: v for k, v in items.items() if k[1] in skip}
    return {k: v for k, v in items.items() if k[1] not in skip}, dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--baseline")
    ap.add_argument("--json")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args()
    top = subprocess.run(["git", "-C", a.repo, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    root = top.stdout.strip() if top.returncode == 0 else None
    if not root:
        print(f"WARN {a.repo}: not a git repo, .gitignore filter skipped", file=sys.stderr)
    unreadable = []
    cur, dropped = load(a.dir, root, unreadable)
    counts = {}
    for v in cur.values():
        for t in v["tools"]:
            counts.setdefault(t, dict.fromkeys(ORDER, 0))[v["sev"]] += 1
    print("## 各工具 x 嚴重度")
    for t, c in sorted(counts.items()):
        print(f"{t}: " + ", ".join(f"{s}={c[s]}" for s in ORDER))
    print(f"\n去重後總數: {len(cur)}（已排除 .gitignore 命中 {len(dropped)} 筆）")
    for k in sorted(dropped):
        print(f"- excluded {k[0]} {k[1]}:{dropped[k]['line']}")
    for u in unreadable:
        print(f"- unreadable {u['file']}: {u['error']}（列入報告「未涵蓋」）")
    print("\n## 清單")
    for k, v in sorted(cur.items(), key=lambda x: ORDER.index(x[1]["sev"])):
        print(f"[{v['sev']}{'~' if v['est'] else ''}] {k[0]} {k[1]}:{v['line']} ({','.join(sorted(v['tools']))})")
    if a.baseline:
        base, _ = load(a.baseline, root)
        new = set(cur) - set(base)
        gone = set(base) - set(cur)
        print(f"\n## 與 baseline 差異: 新增 {len(new)}, 已修復 {len(gone)}, 持續 {len(set(cur) & set(base))}（以規則＋檔案＋命中程式碼比對，行號位移不算新增）")
        for k in sorted(new):
            print(f"+ [{cur[k]['sev']}] {k[0]} {k[1]}:{cur[k]['line']}")
        for k in sorted(gone):
            print(f"- [{base[k]['sev']}] {k[0]} {k[1]}:{base[k]['line']}（baseline 行號）")
    print("\n(~ = 由 level 推估，無 security-severity)")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"findings": [{"rule": k[0], "path": k[1], "line": v["line"], "fingerprint": k[2],
                                     "severity": v["sev"], "tools": sorted(v["tools"])} for k, v in cur.items()],
                       "unreadable": unreadable}, fh, ensure_ascii=False, indent=1)


main()
