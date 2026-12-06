---
name: go-vuln-scan
description: 對 Go 專案做弱點掃描並彙整成單一報告：Semgrep、gosec、govulncheck、Trivy、Gitleaks 統一輸出 SARIF，可選 ZAP/SonarQube。用於弱點掃描、資安檢查、SAST/SCA/Secrets 掃描、產生弱點報告、設計掃描 CI。
---

# Go 弱點掃描

流程：確認並安裝缺少的工具 → 逐一掃描輸出 SARIF → 彙整（剔除 `.gitignore` 檔案）→ 逐筆排查、排除誤報、分高中低風險 → 依門檻判定 → 寫成 `.md` 報告。全程自動完成，最後交付報告檔。

## 1. 前置

- 目標預設為工作目錄；用 `git rev-parse --short HEAD` 取 commit，若 `git status --porcelain` 非空則在報告標註 `+dirty`。
- 範圍只限 Go 專案本體：必須有根目錄 `go.mod`（沒有就停止並告知）。只掃已追蹤的專案檔（`src 副本` 含所有已追蹤且不在排除目錄的檔案，讓 Gitleaks 能抓已 commit 的 `.env`/設定檔並保留工具忽略檔；`go 副本` 僅含 Go/CGO 原始碼、`go.mod`/`go.sum` 與 `go:embed` 替代檔），不掃非專案資料。
- 一律排除：`.claude/`（含 worktrees）、`node_modules/`、`.git/`、`vendor/`、`.doc/`、`.idea/`、`.vscode/`、`dist/`、`build/`，以及其他非 Go 的前端或文件目錄。巢狀 `go.mod`（如 worktree 副本）不掃。
- 未追蹤的 `.env`、`.env.*` 與其他 `.gitignore` 排除的檔案（本機設定、產物）不算專案內容：任何指令都不讀、不 `cat`／`sed`／`grep`／`head`，也不查它們的 git 狀態；掃描工具只餵已追蹤的檔案（見 `{skill_dir}/references/tools.md`），彙整腳本仍以 `git check-ignore` 剔除漏網項目。報告完全不提這些檔案，只寫剔除筆數。已追蹤（`git ls-files` 有列）的檔案即使符合 `.gitignore` 規則仍要掃。
- 目標已有 `.doc/go-vuln-scan/` 或本 skill 產生的 CI 設定 → 讀本 skill 的 `CHANGELOG.md` 定位差異：「破壞性變更」全部項目逐項比對既有產物，命中即直接修改；回應中列出命中項與改動。
- 輸出目錄 `.doc/go-vuln-scan/<yyyyMMddHHmm>/`（工作目錄下，時間以 `date +%Y%m%d%H%M` 取得，同一次掃描沿用同一個），每個工具一個 `.sarif`。
- 檢查工具：`command -v semgrep gosec govulncheck trivy gitleaks`，列出缺少者。
- 缺少的工具直接安裝，不需再問（使用者已授權安裝掃描相依套件）：
  - `brew install semgrep trivy gitleaks`：只裝缺少的；需連網並寫入 Homebrew 目錄（執行環境有 sandbox 時要在 sandbox 外執行），不用 sudo。
  - `go install github.com/securego/gosec/v2/cmd/gosec@latest`、`go install golang.org/x/vuln/cmd/govulncheck@latest`：需連網；裝在 `$(go env GOPATH)/bin`，若不在 PATH，用完整路徑執行。
  - 套件名與安裝方式以官方文件為準；失敗時先看錯誤，不要盲目重試。
  - 安裝後以 `<tool> --version` 驗證，並記錄各工具版本，寫入報告。
  - 仍然失敗的工具列入報告「未涵蓋」並寫明原因，不要假裝掃過。
- ZAP、SonarQube 需要目標 URL、伺服器與 token，不自動安裝或執行；使用者提供後才處理。
- Semgrep 規則（`p/golang`）、govulncheck 弱點資料庫與 Trivy 漏洞資料庫需連網，執行環境預設禁網時要對這三個指令開啟網路；無網路則列入「未涵蓋」。
- Build tag 與 CGO：先讀專案 CLAUDE.md、makefile、CI 設定找出 build 必帶的 tag 與 `CGO_ENABLED`（例：`-tags fts5`、`CGO_ENABLED=1`），govulncheck 加 `-tags <tags>`、gosec 設 `GOFLAGS=-tags=<tags>`。沒帶 tag 時，帶 tag 的檔案不會被分析，或模組編譯失敗導致 govulncheck 沒有輸出。
- 排除旗標（以 `--help` 為準）：Semgrep `--exclude`、gosec `-exclude-dir`、Trivy `--skip-dirs`、Gitleaks 用 `.gitleaksignore` 或設定檔 allowlist；govulncheck 只吃 `./...`，不含無 go.mod 的目錄。
- 彙整後驗證：任何路徑落在排除清單內的項目要剔除，並在報告註明已排除的筆數與原因。
- 各工具參數以目前版本為準：首次使用先跑 `<tool> --help` 確認 SARIF 旗標再執行。`{skill_dir}/references/tools.md` 的指令是起點，未保證對應最新版。

## 2. 掃描（互相獨立，可並行）

先建隔離副本（`{skill_dir}` 為本 `SKILL.md` 所在目錄，副本用 `mktemp -d` 放在專案目錄外）：

```
python3 -I {skill_dir}/scripts/isolate.py <專案根> <src 副本> <go 副本>
```

Semgrep、Trivy、Gitleaks 掃 src 副本；gosec、govulncheck 掃 go 副本（多了 `go:embed` 資源的空白替代檔），並設 `GOWORK=off`。若腳本輸出 `local_replaces` 含指向副本外的路徑，不得讓 Go 分析繞出副本，改列入「未涵蓋」並註明原因。腳本輸出的 `copied`、`go_copied`、`embed_stubs`、`nested_modules`、`local_replaces` 寫進報告附註；掃描與彙整完成後（即使有工具失敗）務必刪除兩份副本。其餘指令與注意事項見 `{skill_dir}/references/tools.md`。重點：

- 退出碼非 0 常代表「有發現」，不是工具失敗；以 `.sarif` 是否產生且可解析為準。
- govulncheck 只報實際呼叫到的弱點，同一 CVE 優先採它的結果，而非 Trivy。
- DAST（ZAP）只對使用者明確指定的測試環境 URL 執行，禁止對正式環境或未授權目標掃描；沒有 URL 就略過並註明。
- SonarQube 需要伺服器與 token，token 以環境變數（`SONAR_TOKEN`）或系統 keychain 提供，不要寫進指令或檔案。

## 3. 彙整

所有掃描結束（或確認失敗列入「未涵蓋」）後才彙整；背景執行中的工具要等它結束，不可先寫報告。

```
python3 -I {skill_dir}/scripts/summarize_sarif.py .doc/go-vuln-scan/<yyyyMMddHHmm> --repo <專案根> [--copy-root <src 副本> --copy-root <go 副本>] [--baseline .doc/go-vuln-scan/<上一次>] [--json .doc/go-vuln-scan/<yyyyMMddHHmm>/summary.json]
```

輸出各工具與各嚴重度數量（含 0 發現工具）、`.gitignore` 剔除清單、SARIF `suppressions` 筆數、讀不到的 SARIF（`summary.json` 的 `unreadable`，列入報告「未涵蓋」）、去重清單（規則/CVE、位置、嚴重度）、與 baseline 的新增／已修復／持續差異。比對 baseline 時，以「規則＋檔案＋命中程式碼」判斷是否為同一筆：優先用 SARIF 的 `partialFingerprints`，其次用 `snippet.text` 去掉空白後的雜湊，兩者都沒有才讀原始檔該行；所以行號位移不算新增，命中的那行程式碼改過就算新增。SARIF 無 security-severity 時以 level 推估（error→High、warning→Medium、note→Low），這只是工具嚴重度，不是最終風險。

## 4. 逐筆排查

去重清單每一筆都要排查，結論以原始碼為準，不以規則名稱或工具嚴重度推論：

- 讀該 `file:line` 前後的程式碼，追資料來源：參數是否來自外部（HTTP request、使用者輸入、檔案內容、LLM 輸出）、中間是否經過驗證／跳脫／路徑邊界檢查。
- SCA：看 govulncheck 是否標為實際呼叫（`called`）；只在 `go.mod` 出現、未呼叫到的 CVE 最高列低風險。
- Secrets：只處理已追蹤檔案的命中，確認是否出現在 git 歷史（`git log --all --oneline -S <片段> -- <檔>`，片段不得超過前 4 字元，禁止加 `-p` 以免印出明文）；命中落在未追蹤檔案（如 `.env`）時直接剔除，不讀檔、不另行查證、不寫進報告。
- 同一規則大量命中（如 G104 數十筆）可分組判定，但每組至少抽讀 3 處並列出位置，組內有例外就拆出來單獨列。
- 有 baseline 時，「持續」的項目在命中程式碼與資料來源都沒變的前提下，可沿用上次判定，報告的依據註明「沿用 <上次掃描目錄>」。上次列為「待確認」的項目，以及「新增」的項目，一律重新排查。

每筆給出一個判定與依據（一句話、引用實際程式碼位置）：

| 判定 | 標準 | 例 |
|---|---|---|
| 高 | 外部或低權限可觸發，造成任意指令執行、憑證外洩、權限／路徑邊界繞過；已追蹤的真實密鑰；有呼叫到的 CVE | request 參數直接進 `exec.Command`；`.env` 已 commit |
| 中 | 需本機存取或特定條件才觸發，或缺少完整性／驗證機制 | 下載腳本未驗雜湊即執行；本機 OAuth 回呼反射未跳脫字串 |
| 低 | 防禦縱深、程式品質、未呼叫到的 CVE | 未處理的 `Close()` 錯誤；HTTP client 未設 timeout |
| 誤報 | 資料來源固定或已驗證，規則條件不成立 | 參數為常數；路徑已過 boundary 檢查；變數名含 `key` 但非密鑰 |

判定不確定時列「待確認」並寫明缺少的證據，不要歸成誤報。

## 5. 門檻

依第 4 步的判定（非工具嚴重度）：

| 判定 | 處置 |
|---|---|
| 高 | 擋合併，7 天內修 |
| 中 | 30 天內修 |
| 低 | 列待辦 |
| Secrets（已追蹤） | 一律擋，立即撤換金鑰（金鑰視同外洩，需 rotate） |

PR 階段只擋「相對 baseline 新增」的問題。

## 6. 報告

依 `{skill_dir}/references/report-template.md` 寫成 `.doc/go-vuln-scan/<yyyyMMddHHmm>/report.md`（使用者指定路徑優先），寫完讀回確認內容完整，引用的行號與原始碼一致；最後回覆附報告路徑與摘要結論。

- 摘要先講結論（是否通過門檻、高／中／低／誤報各幾筆），再列細節。
- 只有一份最終報告：補跑工具或排查結論改變時覆寫同一檔，不留過期版本。
- 例外清單與修補追蹤只填使用者提供的資料，不自行編造核准人或期限。Secrets 不貼明文。

## 7. 排程與 CI

使用者要 CI 設定時，先問用 GitHub Actions 或 GitLab CI，階段配置：

- Pre-commit：Gitleaks
- PR：Semgrep、gosec、govulncheck（只擋新增）
- 主幹建置：Trivy image、SonarQube
- 每日/每週：ZAP + 全量 SCA 重掃（抓新公布 CVE）

SARIF 上傳：小團隊用 GitHub Code Scanning / GitLab Security Dashboard；多專案用 DefectDojo 去重追蹤。

## CHANGELOG 維護

修改本 skill 的 `SKILL.md`／`scripts/`／`references/` 時，同一次改動內：

1. 更新 `CHANGELOG.md` 的「最新改動」日期
2. 本次含移除行為或需既有產物端處理的變更 → 寫進「破壞性變更」（一項一行、新者在上，寫清楚「既有產物中找什麼 → 改成什麼」）；新增與修正不記錄。CHANGELOG 不寫版號

**為何：** 讀完整規範（本檔＋`scripts/`＋`references/`）即得最新規範；CHANGELOG 只負責快速定位既有產物與最新規範的差異，命中即直接修改。只記破壞性變更，檔案不隨改動無限增長，落後多次的專案也能一次看完必須處理的項目；新增與修正的結果已在現行規範內，重跑即自動取得。
