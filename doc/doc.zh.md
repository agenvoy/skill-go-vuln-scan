# go-vuln-scan - 技術文件

最後更新：2026-11-30

> 返回 [README](./README.zh.md)

## 前置需求

- 可載入 `SKILL.md` skill 並執行 shell 指令的 agent harness
- Python 3.9 或更高版本（腳本使用 `str.removeprefix`）
- Git；目標專案須為 Git 儲存庫，且根目錄有已追蹤的 `go.mod`
- Go 工具鏈（用於安裝 gosec、govulncheck 並編譯目標模組）
- Homebrew（用於安裝 Semgrep、Trivy、Gitleaks）
- 網路連線：Semgrep 規則 `p/golang`、govulncheck 弱點資料庫、Trivy 漏洞資料庫皆需連網
- 選用：ZAP（需測試環境 URL）、SonarQube（需伺服器與 `SONAR_TOKEN`）

## 安裝

`<skills-dir>` 為所用 harness 掃描的 skill 目錄。

### 從 GitHub 複製

```bash
git clone https://github.com/agenvoy/skill-go-vuln-scan.git \
    <skills-dir>/go-vuln-scan
```

### 手動安裝

將下列檔案放置於 `<skills-dir>/go-vuln-scan/`：

```
go-vuln-scan/
├── SKILL.md                    # Skill 定義與掃描流程
├── CHANGELOG.md                # 破壞性變更紀錄
├── LICENSE
├── references/
│   ├── tools.md                # 各工具指令、隔離與排除規則
│   └── report-template.md      # 報告範本
└── scripts/
    ├── isolate.py              # 建立追蹤檔隔離副本
    └── summarize_sarif.py      # SARIF 彙整、去重與 baseline 比對
```

### 掃描工具

缺少的工具由 skill 在執行時自動安裝；亦可預先手動安裝：

```bash
brew install semgrep trivy gitleaks
go install github.com/securego/gosec/v2/cmd/gosec@latest
go install golang.org/x/vuln/cmd/govulncheck@latest
```

gosec 與 govulncheck 安裝於 `$(go env GOPATH)/bin`，不在 `PATH` 時 skill 會以完整路徑執行。

## 設定

### 環境變數

| 變數 | 必填 | 說明 |
|------|------|------|
| `SONAR_TOKEN` | 否 | SonarQube token，僅在使用者提供伺服器時使用；不寫進指令或檔案 |
| `GOWORK` | — | skill 對 gosec、govulncheck 固定設為 `off`，避免本機 `go.work` 繞到隔離副本外 |
| `GOFLAGS` | 否 | 專案 build 需要 tag 時，gosec 以 `GOFLAGS=-tags=<tags>` 帶入 |

### Build Tag 與 CGO

skill 會先讀目標專案的 CLAUDE.md、makefile 與 CI 設定，找出 build 必帶的 tag 與 `CGO_ENABLED`（例：`-tags fts5`）。沒帶 tag 時，帶 tag 的檔案不會被分析，或模組編譯失敗導致 govulncheck 沒有輸出。

### 固定排除目錄

`.claude`、`node_modules`、`vendor`、`.git`、`.doc`、`.idea`、`.vscode`、`dist`、`build`，以及巢狀 `go.mod` 所在的子模組。未追蹤檔案與 `.gitignore` 命中的檔案一律不掃；已追蹤的檔案即使符合 `.gitignore` 規則仍會掃描。

## 使用方式

### 基本用法

於 Go 專案根目錄執行：

```
/go-vuln-scan
```

skill 會依序完成：檢查並安裝工具 → 建立隔離副本 → 五個工具輸出 SARIF → 彙整 → 逐筆排查 → 門檻判定 → 寫入報告。產物位於：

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

### 與上次掃描比對

再次執行時，skill 以上一次的輸出目錄作為 baseline，報告列出新增／已修復／持續的項目；「持續」且程式碼未變的項目沿用上次判定，「新增」與「待確認」一律重新排查。

### 設計 CI

```
/go-vuln-scan 幫我設計掃描 CI
```

skill 會先詢問使用 GitHub Actions 或 GitLab CI，再依階段配置：Pre-commit 跑 Gitleaks；PR 跑 Semgrep、gosec、govulncheck（只擋新增）；主幹建置跑 Trivy image 與 SonarQube；每日／每週跑 ZAP 與全量 SCA 重掃。

### 手動執行腳本

建立隔離副本（副本必須在專案目錄外）：

```bash
python3 -I <skills-dir>/go-vuln-scan/scripts/isolate.py \
    "$PWD" /tmp/scan-src /tmp/scan-go
# {"copied": 42, "embed_stubs": 3, "nested_modules": []}
```

彙整 SARIF 並比對 baseline：

```bash
D=.doc/go-vuln-scan/$(date +%Y%m%d%H%M)
python3 -I <skills-dir>/go-vuln-scan/scripts/summarize_sarif.py "$D" \
    --repo "$PWD" \
    --baseline .doc/go-vuln-scan/202611010900 \
    --json "$D/summary.json" \
  || echo "summarize failed: $?" >&2
```

## 介面參考

### Slash Command

| 指令 | 說明 |
|------|------|
| `/go-vuln-scan` | 掃描工作目錄的 Go 專案並產生報告 |
| `/go-vuln-scan` + 指定 URL | 額外對測試環境 URL 執行 ZAP（禁止對正式環境或未授權目標） |
| `/go-vuln-scan` + CI 需求 | 產生 GitHub Actions 或 GitLab CI 掃描設定 |

### 掃描工具

| 類別 | 工具 | 掃描對象 | 輸出 |
|------|------|----------|------|
| SAST | Semgrep（`p/golang`） | src 副本 | `semgrep.sarif` |
| SAST (Go) | gosec | go 副本 | `gosec.sarif` |
| SCA (Go) | govulncheck | go 副本 | `govulncheck.sarif`（stderr 另存 `govulncheck.err`） |
| SCA | Trivy fs | src 副本 | `trivy-fs.sarif` |
| Secrets | Gitleaks（`--redact=100`） | src 副本 | `gitleaks.sarif` |
| 品質 | SonarQube | 需伺服器 | 選用 |
| DAST | ZAP | 測試環境 URL | 選用，原生 JSON |

退出碼非 0 常代表「有發現」；以 `.sarif` 是否產生且可解析判斷成敗。同一 CVE 優先採 govulncheck（只報實際呼叫到的弱點）。

### isolate.py

```
python3 -I isolate.py <repo> <src_copy> <go_copy>
```

| 參數 | 說明 |
|------|------|
| `repo` | 專案根目錄 |
| `src_copy` | 已追蹤 `.go`、根 `go.mod`／`go.sum` 的副本，必須在 `repo` 外 |
| `go_copy` | src 副本加上 `go:embed` 資源的空白替代檔，必須在 `repo` 外 |

stdout 為 JSON：`copied`（複製檔數）、`embed_stubs`（替代檔數）、`nested_modules`（被略過的巢狀模組）。只接受一般檔案（mode `100644`／`100755`），不跟隨符號連結。錯誤：

| 訊息 | 原因 |
|------|------|
| `[Invalid] <dir>: copy must be outside the repo` | 副本路徑位於專案內 |
| `[Not found] <repo>/go.mod: tracked root go.mod is required` | 根目錄沒有已追蹤的 `go.mod` |

### summarize_sarif.py

```
python3 -I summarize_sarif.py <dir> [--repo <root>] [--baseline <dir>] [--json <path>]
```

| 參數 | 預設 | 說明 |
|------|------|------|
| `dir` | — | 含 `*.sarif` 的輸出目錄 |
| `--repo` | `.` | 專案根；用於相對路徑與 `git check-ignore` 剔除 |
| `--baseline` | — | 上一次的輸出目錄，啟用新增／已修復／持續比對 |
| `--json` | — | 寫出 `{"findings": [...], "unreadable": [...]}` |

`findings` 每筆含 `rule`、`path`、`line`、`fingerprint`、`severity`、`tools`。指紋優先序：SARIF `partialFingerprints` → `snippet.text` 去空白後的 SHA-256 → 原始檔該行 → 行號。無 `security-severity` 時以 level 推估（`error`→High、`warning`→Medium、`note`→Low），輸出以 `~` 標示。

### 排查判定與門檻

| 判定 | 標準 | 處置 |
|------|------|------|
| 高 | 外部或低權限可觸發的指令執行、憑證外洩、邊界繞過；有呼叫到的 CVE | 擋合併，7 天內修 |
| 中 | 需本機存取或特定條件；缺少完整性／驗證機制 | 30 天內修 |
| 低 | 防禦縱深、程式品質、未呼叫到的 CVE | 列待辦 |
| 誤報 | 資料來源固定或已驗證，規則條件不成立 | 列入誤報表 |
| 待確認 | 證據不足 | 寫明缺少的證據 |
| Secrets（已追蹤） | — | 一律擋，立即 rotate |

### 報告結構

`report.md` 依 `references/report-template.md`：摘要（結論、各判定筆數、範圍與工具版本、未涵蓋、與上次差異）→ 高／中／低風險 → 待確認 → 誤報 → 已排除 → 例外清單 → 修補追蹤。各節無項目寫「無」；Secrets 不貼明文；例外清單與修補追蹤只填使用者提供的資料。
