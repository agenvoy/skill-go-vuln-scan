# go-vuln-scan - Documentation

Last updated: 2026-12-07

> Back to [README](../README.md)

## Prerequisites

- An agent harness that loads `SKILL.md` skills and runs shell commands
- Python 3.9 or higher (the scripts use `str.removeprefix`)
- Git; the target project must be a Git repository with a tracked root `go.mod`
- Go toolchain (to install gosec and govulncheck and compile the target module)
- Homebrew (to install Semgrep, Trivy, and Gitleaks)
- Network access: Semgrep rules `p/golang`, the govulncheck vulnerability database, and the Trivy vulnerability database all require it
- Optional: ZAP (needs a test environment URL), SonarQube (needs a server and `SONAR_TOKEN`)

## Installation

`<skills-dir>` is the skill directory your harness scans.

### Clone from GitHub

```bash
git clone https://github.com/agenvoy/skill-go-vuln-scan.git \
    <skills-dir>/go-vuln-scan
```

### Manual Installation

Place these files under `<skills-dir>/go-vuln-scan/`:

```
go-vuln-scan/
├── SKILL.md                    # Skill definition and scan workflow
├── CHANGELOG.md                # Breaking changes
├── LICENSE
├── references/
│   ├── tools.md                # Tool commands, isolation and exclusion rules
│   └── report-template.md      # Report template
└── scripts/
    ├── isolate.py              # Build tracked-file isolated copies
    └── summarize_sarif.py      # SARIF summary, dedup, and baseline diff
```

### Scanners

The skill installs missing tools at run time; install them ahead of time if preferred:

```bash
brew install semgrep trivy gitleaks
go install github.com/securego/gosec/v2/cmd/gosec@latest
go install golang.org/x/vuln/cmd/govulncheck@latest
```

gosec and govulncheck land in `$(go env GOPATH)/bin`; when that directory is not on `PATH`, the skill runs them by full path.

## Configuration

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `SONAR_TOKEN` | No | SonarQube token, used only when a server is provided; never written into commands or files |
| `GOWORK` | — | Forced to `off` for gosec and govulncheck so a local `go.work` cannot reach outside the isolated copy |
| `GOFLAGS` | No | Passes `-tags=<tags>` to gosec when the build needs tags |
| `CGO_ENABLED` | No | Set per project requirements when the module uses CGO (e.g. `CGO_ENABLED=1`) |
| `GOPRIVATE` | No | Private modules that fail to build offline or without credentials are listed under uncovered |

### Build Tags and CGO

The skill first reads the target project's CLAUDE.md, makefile, and CI config to find required build tags and `CGO_ENABLED` (e.g. `-tags fts5`, `CGO_ENABLED=1`). Without the tags, tagged files go unanalyzed, or the module fails to compile and govulncheck produces no output. `go_copy` also includes CGO and assembly files (`.c`, `.h`, `.cc`, `.cpp`, `.cxx`, `.hh`, `.hpp`, `.s`, `.S`, `.syso`).

### Fixed Exclusions

`.claude`, `node_modules`, `vendor`, `.git`, `.doc`, `.idea`, `.vscode`, `dist`, `build`, plus any submodule with a nested `go.mod`. Untracked files and `.gitignore` matches are never scanned, and the report records only the total `.gitignore` dropped count without filenames; tracked files are included in `src_copy` even when they match a `.gitignore` rule.

## Usage

### Basic

Run from the Go project root:

```
/go-vuln-scan
```

The skill checks and installs tools → creates isolated copies outside the repo with `mktemp -d` → runs five scanners to SARIF → summarizes → triages each finding → applies thresholds → writes the report, then deletes both copies. When the working tree has uncommitted changes, the report header appends `+dirty` to the commit hash. Output lands in:

```
.doc/go-vuln-scan/<yyyyMMddHHmm>/
├── semgrep.sarif
├── gosec.sarif
├── govulncheck.sarif
├── trivy-fs.sarif
├── gitleaks.sarif
├── summary.json
└── report.md
```

### Compare with the Previous Scan

On later runs the skill uses the previous output directory as the baseline, and the report lists new, fixed, and persistent findings. Persistent findings with unchanged code and data source keep their previous verdict; new and unconfirmed findings are always re-triaged.

### Design CI

```
/go-vuln-scan design a scanning CI for this repo
```

The skill asks whether to target GitHub Actions or GitLab CI, then stages the scanners: Gitleaks at pre-commit; Semgrep, gosec, and govulncheck on PRs (blocking only new findings); Trivy image and SonarQube on mainline builds; ZAP and a full SCA rescan daily or weekly.

### Run the Scripts Manually

Build the isolated copies (they must live outside the project directory and be distinct, non-nested directories):

```bash
SRC_COPY=$(mktemp -d)
GO_COPY=$(mktemp -d)
# Build src_copy and go_copy, and inspect local replace directives in go.mod
python3 -I <skills-dir>/go-vuln-scan/scripts/isolate.py \
    "$PWD" "$SRC_COPY" "$GO_COPY"
# {"copied": 48, "go_copied": 42, "embed_stubs": 3, "nested_modules": [], "local_replaces": []}
```

Summarize SARIF and diff against a baseline:

```bash
D=.doc/go-vuln-scan/$(date +%Y%m%d%H%M)
# Pass --copy-root to strip isolated copy absolute path prefixes
python3 -I <skills-dir>/go-vuln-scan/scripts/summarize_sarif.py "$D" \
    --repo "$PWD" \
    --copy-root "$SRC_COPY" \
    --copy-root "$GO_COPY" \
    --baseline .doc/go-vuln-scan/202611010900 \
    --json "$D/summary.json" \
  || echo "summarize failed: $?" >&2
```

## Interface Reference

### Slash Command

| Command | Description |
|---------|-------------|
| `/go-vuln-scan` | Scan the Go project in the working directory and write a report |
| `/go-vuln-scan` + URL | Also run ZAP against the given test environment URL (never production or unauthorized targets) |
| `/go-vuln-scan` + CI request | Generate a GitHub Actions or GitLab CI scanning setup |

### Scanners

| Category | Tool | Target | Output |
|----------|------|--------|--------|
| SAST | Semgrep (`--metrics=off --config p/golang`) | src copy | `semgrep.sarif` |
| SAST (Go) | gosec (`GOWORK=off`) | go copy | `gosec.sarif` |
| SCA (Go) | govulncheck (`GOWORK=off`) | go copy | `govulncheck.sarif` (stderr saved to `govulncheck.err`) |
| SCA | Trivy fs (`--scanners vuln`) | src copy | `trivy-fs.sarif` |
| Secrets | Gitleaks (`--redact=100`) | src copy | `gitleaks.sarif` |
| Quality | SonarQube | needs a server | optional |
| DAST | ZAP | test environment URL | optional, native JSON |

A non-zero exit code usually means "findings", not failure; success is judged by whether the `.sarif` exists and parses. For the same CVE, govulncheck wins because it reports only reachable vulnerabilities.

### isolate.py

```
python3 -I isolate.py <repo> <src_copy> <go_copy>
```

| Argument | Description |
|----------|-------------|
| `repo` | Project root |
| `src_copy` | All tracked regular files outside excluded dirs and nested modules (including committed `.env`, configs, and tool ignore files); must be outside `repo` |
| `go_copy` | Tracked Go/CGO/assembly files, root `go.mod`/`go.sum`, and empty stand-ins for `//go:embed` resources; must be outside `repo` |

stdout is JSON: `copied` (`src_copy` count), `go_copied` (`go_copy` count), `embed_stubs` (stand-ins created), `nested_modules` (skipped submodules), and `local_replaces` (local `replace` paths in `go.mod`). Only regular files (mode `100644`/`100755`) are copied, and symlinks are never followed. Errors:

| Message | Cause |
|---------|-------|
| `[Invalid] <dir>: copy must be outside the repo` | A copy path equals or lies inside the project |
| `[Invalid] src_copy and go_copy must be distinct, non-nested directories` | The two copies are identical or nested |
| `[Not found] <repo>/go.mod: tracked root go.mod is required` | No tracked root `go.mod` |

### summarize_sarif.py

```
python3 -I summarize_sarif.py <dir> [--repo <root>] [--copy-root <dir> ...] [--baseline <dir>] [--json <path>]
```

| Argument | Default | Description |
|----------|---------|-------------|
| `dir` | — | Output directory containing `*.sarif` |
| `--repo` | `.` | Project root; used for relative paths and `git check-ignore` filtering |
| `--copy-root` | `[]` | Repeatable; strips isolated copy absolute path prefixes into repo-relative paths |
| `--baseline` | — | Previous output directory; enables new/fixed/persistent diff |
| `--json` | — | Writes `findings`, `unreadable`, `suppressed`, `excluded_gitignore`, and optional `diff` |

Each `findings` entry has `rule`, `path`, `line`, `fingerprint`, `severity`, `tools`, and `message`, plus `status` (`new`/`persisted`) when `--baseline` is set. Tools with zero findings still appear in per-tool counts; SARIF entries with `suppressions` are skipped and counted in `suppressed`; duplicate keys keep the highest severity (preferring non-estimated on ties). Fingerprint precedence: sorted SARIF `partialFingerprints` (excluding `"requires login"`) → SHA-256 of whitespace-stripped `snippet.text` → the source line → the line number. Without `security-severity`, severity is estimated from level (`error`→High, `warning`→Medium, `note`→Low) and marked `~` in the output.

### Triage Verdicts and Thresholds

| Verdict | Criteria | Action |
|---------|----------|--------|
| High | Command execution, credential leak, or boundary bypass reachable externally or with low privilege; tracked secret; reachable CVE | Block merge, fix within 7 days |
| Medium | Needs local access or specific conditions; missing integrity or validation | Fix within 30 days |
| Low | Defense in depth, code quality, unreachable CVE | Backlog |
| False positive | Data source is fixed or validated; rule condition does not hold | Listed in the false-positive table |
| Unconfirmed | Insufficient evidence | State the missing evidence |
| Secrets (tracked) | Check history via `git log --all --oneline -S <prefix>` (without `-p`) | Always block, rotate immediately |

### Report Structure

`report.md` follows `references/report-template.md`: summary (verdict, counts per judgment including `.gitignore` and `suppressed`, scope and tool versions, uncovered tools, diff with the previous scan) → High/Medium/Low (with `status` column) → Unconfirmed → False positives → Excluded (count only for `.gitignore`, no filenames) → Exceptions → Remediation tracking → Notes (`isolate.py` output). Empty sections read "None"; secrets are never shown in plain text; exceptions and remediation tracking contain only user-provided data.

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
