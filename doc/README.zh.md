最後更新：2026-11-30

> [!NOTE]
> 此 README 由 [SKILL](https://github.com/agenvoy/skill-readme-generate) 生成，英文版請參閱 [這裡](../README.md)。<br>
> 此 skill 的實作內容全由 agent 生成，開發者僅針對 input / output 進行調整。

***

<p align="center">
<strong>FIVE SCANNERS, ONE TRIAGED VULNERABILITY REPORT FOR GO!</strong>
</p>

<p align="center">
<a href="LICENSE"><img src="https://img.shields.io/github/license/agenvoy/skill-go-vuln-scan?include_prereleases&style=for-the-badge" alt="License"></a>
</p>

***

> Go 弱點掃描 agent skill，具備五工具 SARIF 彙整、追蹤檔隔離與逐筆原始碼排查

## 目錄

- [功能特點](#功能特點)
- [架構](#架構)
- [授權](#授權)

## 功能特點

> 安裝至 `<skills-dir>/go-vuln-scan/` · [完整文件](./doc.zh.md)

- **五工具統一 SARIF** — Semgrep、gosec、govulncheck、Trivy、Gitleaks 全部輸出 SARIF，由彙整腳本依規則與位置去重成單一清單，缺少的工具自動安裝。
- **只掃 Git 追蹤檔** — 以 `git ls-files` 白名單建立專案外的隔離副本，未追蹤的 `.env` 與本機產物從不被讀取，`go:embed` 資源以空白替代檔維持可編譯。
- **逐筆原始碼排查** — 每筆發現都回到原始碼追資料來源，判定為高／中／低／誤報／待確認，不以規則名稱或工具嚴重度直接定案。
- **依命中程式碼比對 baseline** — 以 SARIF 指紋或程式碼片段雜湊辨識同一筆，行號位移不算新增，PR 只擋相對上次新增的問題。
- **門檻驅動的單一報告** — 高風險 7 天、中風險 30 天、已追蹤密鑰立即擋合併，結論與修補追蹤寫進同一份 `report.md`。

## 架構

> [完整架構](./architecture.zh.md)

```mermaid
graph TB
    User[使用者] -->|/go-vuln-scan| SKILL[SKILL.md<br/>流程協調]
    SKILL --> Isolate[isolate.py<br/>追蹤檔隔離副本]
    Isolate --> Scanners[Semgrep / gosec / govulncheck<br/>Trivy / Gitleaks]
    Scanners --> SARIF[.sarif 檔]
    SARIF --> Summarize[summarize_sarif.py<br/>去重與 baseline 比對]
    Summarize --> Triage[逐筆排查]
    Triage --> Report[report.md]
```

## 授權

本專案採用 [MIT LICENSE](LICENSE)。
