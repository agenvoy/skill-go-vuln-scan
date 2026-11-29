# 工具指令（起點，使用前以 `--help` 核對）

| 類別 | 工具 | 指令 |
|---|---|---|
| SAST | Semgrep | `semgrep scan --config p/golang --sarif --output .doc/go-vuln-scan/D/semgrep.sarif .` |
| SAST (Go) | gosec | `GOWORK=off GOFLAGS=-tags=<tags> gosec -fmt sarif -out .doc/go-vuln-scan/D/gosec.sarif ./...` |
| SCA (Go) | govulncheck | `GOWORK=off govulncheck -tags <tags> -format sarif ./... > .doc/go-vuln-scan/D/govulncheck.sarif`（stderr 另存 `govulncheck.err`，空的 `.sarif` 代表失敗） |
| SCA/容器 | Trivy | `trivy fs --skip-files .env --skip-files '.env.*' --format sarif -o .doc/go-vuln-scan/D/trivy-fs.sarif .`；映像：`trivy image --format sarif -o .doc/go-vuln-scan/D/trivy-image.sarif <image>` |
| Secrets | Gitleaks | `gitleaks dir --redact=100 --report-format sarif --report-path <原專案輸出絕對路徑>/gitleaks.sarif .`：僅限下述隔離副本，禁止在原工作目錄執行 |
| 品質 | SonarQube | 匯入 Go 覆蓋率（`go test -coverprofile`）與 SARIF（`sonar.sarifReportPaths`），需伺服器 |
| DAST | ZAP | `zap-baseline.py -t <測試環境URL> -J zap.json`；API：`zap-api-scan.py -t openapi.yaml -f openapi`。ZAP 原生非 SARIF，需轉換或直接引用 JSON |

## 先隔離輸入（必要）

以 `python3 -I <skill_dir>/scripts/isolate.py <專案根> <src 副本> <go 副本>` 建立，腳本實作下列規則；腳本不適用（例：需要額外的追蹤資源）時才手動照規則處理。上表的 `.` 與 `./...` 一律在隔離副本內執行（gosec、govulncheck 用 go 副本，其餘用 src 副本），輸出改為原專案 `.doc/go-vuln-scan/D/` 的絕對路徑。以 `git ls-files --stage -z` 為唯一輸入白名單，過濾排除目錄及巢狀模組，只複製工作樹中的已追蹤一般 `.go`、根 `go.mod` 和 `go.sum`；不得跟隨符號連結、加入未追蹤檔案或先掃再過濾。Go 編譯若需要排除範圍的 `go:embed` 資源，可依已追蹤 Go 指示與追蹤路徑建立空白替代檔，僅放在 Go 分析用的第二份副本，並記錄限制。Go 分析設 `GOWORK=off`；相對或絕對的本機模組替換不允許繞到隔離副本外。Gitleaks 僅可在沒有其他內容的隔離副本以 `gitleaks dir --redact=100` 掃描目前追蹤的快照；不掃整個專案目錄或歷史，只有追蹤檔案命中才依 SKILL 的排查規則查該檔歷史。

## 排除（只掃 Go 專案本體）

排除：`.claude`、`node_modules`、`vendor`、`.git`、`.doc`、`.idea`、`.vscode`、`dist`、`build`

- Semgrep：每個目錄加 `--exclude <dir>`
- gosec：`-exclude-dir=.claude -exclude-dir=node_modules ...`
- Trivy：`--skip-dirs .claude,node_modules,vendor,.doc`；另加 `--skip-files .env --skip-files '.env.*'`
- Gitleaks：`.gitleaksignore` 或設定檔 allowlist 路徑
- 旗標以 `--help` 為準。

## 注意

- govulncheck 需要可編譯的模組；失敗先在 go 副本確認 `GOWORK=off go build -tags <tags> ./...`。`<tags>` 取自專案 CLAUDE.md、makefile 或 CI；沒有 build tag 就省略 `-tags` 與 `GOFLAGS`。
- Gitleaks 只掃暫存區：`gitleaks protect --staged`（新版可能為 `gitleaks git --staged`，以 help 為準）。
- Trivy 首次執行會下載資料庫，離線會失敗，需註明。
- 例外機制：Semgrep `.semgrepignore` / `# nosemgrep`、gosec `#nosec`、Trivy `.trivyignore`、Gitleaks `.gitleaksignore`。例外必須同步登錄到報告例外清單（理由、核准人、到期日）。
