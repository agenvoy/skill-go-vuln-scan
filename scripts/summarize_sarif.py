#!/usr/bin/env python3
"""Summarize SARIF files in a directory; optional diff against a baseline dir."""
import argparse, glob, hashlib, json, os, re, subprocess, sys
from urllib.parse import unquote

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


def rel(path, root, copy_roots=()):
    if path.startswith("file://"):
        path = unquote(path[7:])
    if os.path.isabs(path):
        rp = os.path.realpath(path)
        for cr in copy_roots:
            if rp == cr or rp.startswith(cr + os.sep):
                path = os.path.relpath(rp, cr)
                break
        else:
            if root:
                rr = os.path.realpath(root)
                if rp == rr or rp.startswith(rr + os.sep):
                    path = os.path.relpath(rp, rr)
    path = path.replace("\\", "/")
    if not os.path.isabs(path):
        path = os.path.normpath(path)
        if path == ".":
            return ""
    return path


def ignored(paths, root):
    if not root or not paths:
        return set()
    rel_paths = [p for p in paths if not os.path.isabs(p) and not p.startswith("..")]
    if not rel_paths:
        return set()
    r = subprocess.run(["git", "-C", root, "check-ignore", "--stdin"], input="\n".join(rel_paths),
                       capture_output=True, text=True)
    if r.returncode not in (0, 1):
        print(f"WARN git check-ignore: {r.stderr.strip()}", file=sys.stderr)
        return set()
    return set(r.stdout.split("\n")) - {""}


def source_line(root, path, line):
    if not root or not path or line <= 0 or os.path.isabs(path) or path.startswith(".."):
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
    for _, v in sorted((res.get("partialFingerprints") or {}).items()):
        if isinstance(v, str) and v and "requires login" not in v.lower():
            return "fp:" + v
    text = (region.get("snippet") or {}).get("text") or source_line(root, path, line)
    text = re.sub(r"\s+", "", text)
    if text:
        return "code:" + hashlib.sha256(text.encode()).hexdigest()[:16]
    return f"line:{line}"


def short_msg(res):
    txt = (res.get("message") or {}).get("text") or ""
    line = txt.strip().splitlines()[0] if txt.strip() else ""
    return line[:200]


def load(d, root, unreadable=None, copy_roots=()):
    items = {}
    seen = {}
    tools_loaded = []
    suppressed = 0
    for f in sorted(glob.glob(os.path.join(d, "*.sarif"))):
        tool = os.path.basename(f)[:-6]
        try:
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:
            print(f"WARN {f}: unreadable ({e})", file=sys.stderr)
            if unreadable is not None:
                unreadable.append({"tool": tool, "file": os.path.basename(f), "error": str(e)})
            continue
        tools_loaded.append(tool)
        for run in data.get("runs", []):
            rules = {r.get("id"): r for r in run.get("tool", {}).get("driver", {}).get("rules", [])}
            for res in run.get("results") or []:
                if res.get("suppressions"):
                    suppressed += 1
                    continue
                rid = res.get("ruleId", "?")
                loc = (res.get("locations") or [{}])[0].get("physicalLocation", {})
                path = loc.get("artifactLocation", {}).get("uri", "")
                if path:
                    path = rel(path, root, copy_roots)
                region = loc.get("region", {})
                line = region.get("startLine", 0)
                s, est = sev(rules.get(rid), res)
                fp = fingerprint(res, region, root, path, line)
                base = (rid, path, fp)
                if (base, line) not in seen:
                    n = sum(1 for (b, _) in seen if b == base)
                    seen[(base, line)] = (rid, path, fp, n)
                key = seen[(base, line)]
                msg = short_msg(res)
                if key not in items:
                    items[key] = {"tools": {tool}, "sev": s, "est": est, "line": line, "msg": msg}
                else:
                    e = items[key]
                    e["tools"].add(tool)
                    if ORDER.index(s) < ORDER.index(e["sev"]) or (s == e["sev"] and not est and e["est"]):
                        e["sev"], e["est"] = s, est
                    if not e["msg"] and msg:
                        e["msg"] = msg
    skip = ignored(sorted({k[1] for k in items if k[1]}), root)
    dropped = {k: v for k, v in items.items() if k[1] in skip}
    kept = {k: v for k, v in items.items() if k[1] not in skip}
    return kept, dropped, tools_loaded, suppressed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--baseline")
    ap.add_argument("--json")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--copy-root", action="append", default=[])
    a = ap.parse_args()
    top = subprocess.run(["git", "-C", a.repo, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    root = top.stdout.strip() if top.returncode == 0 else None
    if not root:
        print(f"WARN {a.repo}: not a git repo, .gitignore filter skipped", file=sys.stderr)
    copy_roots = tuple(os.path.realpath(c) for c in a.copy_root)
    unreadable = []
    cur, dropped, tools_loaded, suppressed = load(a.dir, root, unreadable, copy_roots)
    counts = {t: dict.fromkeys(ORDER, 0) for t in sorted(tools_loaded)}
    for v in cur.values():
        for t in v["tools"]:
            counts.setdefault(t, dict.fromkeys(ORDER, 0))[v["sev"]] += 1
    print("## 各工具 x 嚴重度")
    for t, c in sorted(counts.items()):
        print(f"{t}: " + ", ".join(f"{s}={c[s]}" for s in ORDER))
    print(f"\n去重後總數: {len(cur)}（已排除 .gitignore 命中 {len(dropped)} 筆，SARIF suppressed {suppressed} 筆）")
    for k in sorted(dropped):
        print(f"- excluded {k[0]} {k[1]}:{dropped[k]['line']}")
    for u in unreadable:
        print(f"- unreadable {u['file']}: {u['error']}（列入報告「未涵蓋」）")
    print("\n## 清單")
    for k, v in sorted(cur.items(), key=lambda x: ORDER.index(x[1]["sev"])):
        print(f"[{v['sev']}{'~' if v['est'] else ''}] {k[0]} {k[1]}:{v['line']} ({','.join(sorted(v['tools']))})")
    diff_obj = None
    new_keys = set()
    if a.baseline:
        base_unreadable = []
        base, _, _, _ = load(a.baseline, root, base_unreadable, copy_roots)
        new_keys = set(cur) - set(base)
        gone_keys = set(base) - set(cur)
        persisted_keys = set(cur) & set(base)
        print(f"\n## 與 baseline 差異: 新增 {len(new_keys)}, 已修復 {len(gone_keys)}, 持續 {len(persisted_keys)}（以規則＋檔案＋命中程式碼比對，行號位移不算新增）")
        for u in base_unreadable:
            print(f"! baseline unreadable {u['file']}: {u['error']}（差異可能含誤判新增）")
        for k in sorted(new_keys):
            print(f"+ [{cur[k]['sev']}] {k[0]} {k[1]}:{cur[k]['line']}")
        for k in sorted(gone_keys):
            print(f"- [{base[k]['sev']}] {k[0]} {k[1]}:{base[k]['line']}（baseline 行號）")
        diff_obj = {
            "new": [{"rule": k[0], "path": k[1], "line": cur[k]["line"], "fingerprint": k[2],
                     "severity": cur[k]["sev"], "tools": sorted(cur[k]["tools"])} for k in sorted(new_keys)],
            "gone": [{"rule": k[0], "path": k[1], "line": base[k]["line"], "fingerprint": k[2],
                      "severity": base[k]["sev"], "tools": sorted(base[k]["tools"])} for k in sorted(gone_keys)],
            "persisted": len(persisted_keys),
            "baseline_unreadable": base_unreadable,
        }
    print("\n(~ = 由 level 推估，無 security-severity)")
    if a.json:
        findings = []
        for k, v in cur.items():
            item = {"rule": k[0], "path": k[1], "line": v["line"], "fingerprint": k[2],
                    "severity": v["sev"], "tools": sorted(v["tools"]), "message": v["msg"]}
            if a.baseline:
                item["status"] = "new" if k in new_keys else "persisted"
            findings.append(item)
        out = {"findings": findings, "unreadable": unreadable, "suppressed": suppressed,
               "excluded_gitignore": len(dropped)}
        if diff_obj is not None:
            out["diff"] = diff_obj
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)


main()
