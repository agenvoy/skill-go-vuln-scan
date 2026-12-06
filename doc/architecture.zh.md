# go-vuln-scan - 架構

最後更新：2026-12-07

> 返回 [README](./README.zh.md)

## 概覽

```mermaid
graph TB
    User[使用者] -->|/go-vuln-scan| SKILL[SKILL.md<br/>流程協調]
    SKILL --> Pre[前置檢查<br/>go.mod / build tag / 工具安裝]
    Pre --> Isolate[isolate.py]
    Isolate --> Src[src 副本]
    Isolate --> Go[go 副本]
    Src --> SrcScan[Semgrep / Trivy / Gitleaks]
    Go --> GoScan[gosec / govulncheck]
    SrcScan --> SARIF[.doc/go-vuln-scan/時間戳/*.sarif]
    GoScan --> SARIF
    SARIF --> Summarize[summarize_sarif.py]
    Baseline[上一次輸出目錄] -.-> Summarize
    Summarize --> Triage[逐筆排查與門檻]
    Triage --> Report[report.md]
```

## Module: SKILL.md（流程協調）

定義掃描範圍、工具安裝、排查標準與門檻，協調腳本與掃描器的執行順序。

```mermaid
graph TB
    subgraph SKILL.md
        Scope[1. 前置<br/>範圍、排除、工具檢查] --> Scan[2. 掃描<br/>可並行]
        Scan --> Sum[3. 彙整<br/>等所有工具結束]
        Sum --> Triage[4. 逐筆排查]
        Triage --> Gate[5. 門檻]
        Gate --> Rep[6. 報告]
        CI[7. 排程與 CI<br/>使用者要求時]
    end
    Tools[references/tools.md] --> Scan
    Tmpl[references/report-template.md] --> Rep
    Brew[brew / go install] --> Scope
```

## Module: isolate.py（追蹤檔隔離）

以 `git ls-files --stage -z` 為唯一白名單，在專案外建立互不重疊的 `src` 與 `go` 兩份掃描輸入，並檢查 `go.mod` 本地 `replace`。

```mermaid
graph TB
    subgraph isolate.py
        Guard[路徑保護<br/>專案外、互不相同且非巢狀] --> LS[git ls-files --stage -z]
        LS --> Mode{mode 100644/100755?}
        Mode -->|否| Skip[略過符號連結與 submodule]
        Mode -->|是| Excl{位於排除目錄?}
        Excl -->|是| Skip
        Excl -->|否| Nested{位於巢狀 go.mod 下?}
        Nested -->|是| Skip
        Nested -->|否| CopySrc[複製全部已追蹤檔至 src 副本]
        Nested -->|否| SelGo[篩選 Go/CGO/組語與根 go.mod/go.sum]
        SelGo --> CopyGo[複製至 go 副本]
        SelGo --> Embed[解析 //go:embed]
        Embed --> Stub[在 go 副本建立空白替代檔]
        SelGo --> RepCheck[檢查 go.mod 本地 replace]
    end
    Repo[專案根] --> Guard
    CopySrc --> Out[stdout JSON<br/>copied / go_copied / embed_stubs<br/>nested_modules / local_replaces]
    Stub --> Out
    RepCheck --> Out
```

## Module: summarize_sarif.py（彙整與比對）

讀取輸出目錄內所有 `.sarif`，正規化隔離副本路徑、過濾 suppression、推估嚴重度、計算指紋、去重並剔除 `.gitignore` 命中。

```mermaid
graph TB
    subgraph summarize_sarif.py
        Load[讀取 *.sarif<br/>保留 0 發現工具] -->|解析失敗| Unread[unreadable 清單]
        Load --> Supp{有 suppressions?}
        Supp -->|是| CountSupp[略過並計入 suppressed]
        Supp -->|否| Norm[路徑正規化<br/>--copy-root 與 file:// 解碼]
        Norm --> Sev{有 security-severity?}
        Sev -->|是| Score[分數換算<br/>≥9 Critical / ≥7 High / ≥4 Medium]
        Sev -->|否| Level[level 推估<br/>error/warning/note]
        Norm --> FP[指紋<br/>排序 partialFingerprints → snippet 雜湊 → 原始碼行 → 行號]
        Score --> Dedup[依 規則+檔案+指紋 去重<br/>合併工具並取較高嚴重度]
        Level --> Dedup
        FP --> Dedup
        Dedup --> Ignore[git check-ignore 剔除]
        Ignore --> Print[各工具 x 嚴重度 / 清單]
        Ignore --> Diff[baseline 差異<br/>新增 / 已修復 / 持續]
        Ignore --> JSON[summary.json<br/>findings / suppressed / diff]
    end
    Base[baseline 目錄] --> Diff
```

## Module: 掃描器配置

各掃描器依類別對應不同副本，選用工具需使用者提供資源才執行。

```mermaid
graph LR
    subgraph src 副本
        Semgrep[Semgrep<br/>--metrics=off p/golang]
        Trivy[Trivy fs<br/>--scanners vuln]
        Gitleaks[Gitleaks<br/>--redact=100]
    end
    subgraph go 副本 GOWORK=off
        Gosec[gosec<br/>GOFLAGS=-tags]
        Govuln[govulncheck<br/>-tags]
    end
    subgraph 選用
        ZAP[ZAP<br/>需測試環境 URL]
        Sonar[SonarQube<br/>需伺服器與 SONAR_TOKEN]
    end
    Semgrep --> Out[*.sarif]
    Trivy --> Out
    Gitleaks --> Out
    Gosec --> Out
    Govuln --> Out
```

## 資料流

```mermaid
sequenceDiagram
    participant U as 使用者
    participant A as Agent（SKILL.md）
    participant I as isolate.py
    participant S as 掃描器
    participant M as summarize_sarif.py
    participant R as report.md
    U->>A: /go-vuln-scan
    A->>A: 確認 go.mod、build tag、工具版本與 +dirty
    A->>I: 專案根、mktemp src 副本、go 副本
    I-->>A: copied / go_copied / embed_stubs / nested_modules / local_replaces
    A->>S: 並行掃描兩份副本
    S-->>A: 各工具 .sarif
    A->>M: 輸出目錄 + --repo + --copy-root + --baseline
    M-->>A: 去重清單、剔除與 suppressed 筆數、baseline 差異
    A->>A: 刪除兩份副本（含失敗時）
    A->>A: 逐筆讀原始碼、追資料來源、判定
    A->>R: 依範本寫入並讀回核對行號
    A-->>U: 報告路徑與結論
```

## 排查判定狀態機

```mermaid
stateDiagram-v2
    [*] --> 去重項目
    去重項目 --> 沿用判定: baseline 持續且程式碼未變
    去重項目 --> 讀原始碼: 新增或上次待確認
    讀原始碼 --> 高: 外部可觸發 / 已追蹤密鑰 / 有呼叫的 CVE
    讀原始碼 --> 中: 需本機或特定條件
    讀原始碼 --> 低: 防禦縱深 / 未呼叫的 CVE
    讀原始碼 --> 誤報: 來源固定或已驗證
    讀原始碼 --> 待確認: 證據不足
    高 --> 擋合併
    中 --> 三十天內修
    低 --> 待辦
    擋合併 --> [*]
    三十天內修 --> [*]
    待辦 --> [*]
    誤報 --> [*]
    待確認 --> [*]
    沿用判定 --> [*]
```

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
