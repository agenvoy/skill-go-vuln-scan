最後更新：2026-12-07

> [!NOTE]
> 此 README 由 [SKILL](https://github.com/agenvoy/skill-readme-generate) 生成。<br>
> 此 skill 的實作內容全由 agent 生成，開發者僅針對 input / output 進行調整。

***

<p align="center">
<strong>FIVE SCANNERS, ONE TRIAGED VULNERABILITY REPORT FOR GO!</strong>
</p>

<p align="center">
<a href="../LICENSE"><img src="https://img.shields.io/github/license/agenvoy/skill-go-vuln-scan?include_prereleases&style=for-the-badge" alt="License"></a>
</p>

<p align="center">
<a href="../README.md">English</a> · <strong>繁體中文</strong> · <a href="./README.ja.md">日本語</a> · <a href="./README.ko.md">한국어</a>
</p>

***

> Go 弱點掃描 agent skill，具備五工具 SARIF 彙整、追蹤檔隔離與逐筆原始碼排查

## 目錄

- [功能特點](#功能特點)
- [架構](#架構)
- [授權](#授權)
- [Author](#author)

## 功能特點

> 安裝至 `<skills-dir>/go-vuln-scan/` · [完整文件](./doc.zh.md)

- **五工具統一 SARIF** — Semgrep、gosec、govulncheck、Trivy 與 Gitleaks 統一輸出 SARIF，彙整腳本自動去重、過濾 suppression 並安裝缺少的工具。
- **只掃 Git 追蹤檔** — 以追蹤白名單在專案外建立隔離副本，未追蹤的密鑰檔與本機產物絕不被讀取，並以空白替代檔維持嵌入式資源與 CGO 可編譯。
- **逐筆原始碼排查** — 每筆發現皆回到原始碼追蹤資料來源，判定為高、中、低風險、誤報或待確認，不直接沿用規則名稱或工具嚴重度。
- **依命中程式碼比對 baseline** — 透過 SARIF 指紋或程式碼片段雜湊辨識同一筆弱點，行號位移不計為新增，PR 門檻只阻擋新引入的問題。
- **門檻驅動的單一報告** — 高風險七天內修補、中風險三十天內修補、已追蹤密鑰立即阻擋合併，所有結論與修補追蹤集中在同一份報告。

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

本專案採用 [MIT LICENSE](../LICENSE)。

## Author

Just [open an issue](https://github.com/agenvoy/skill-go-vuln-scan/issues/new) to share an idea.

<a href="https://github.com/agenvoy/skill-go-vuln-scan/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=agenvoy/skill-go-vuln-scan&cache_bust=2026-12-07" alt="skill-go-vuln-scan contributors" />
</a>

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
