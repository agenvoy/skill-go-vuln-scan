# Changelog

Last updated: 2026-11-30

## Breaking changes

- baseline 比對由「規則＋檔案＋行號」改為「規則＋檔案＋命中程式碼」：舊報告「與上次差異」的新增／已修復數含行號位移，不能和新版數字直接比較；需要對照時以新版腳本重跑彙整（`--baseline` 指向舊目錄即可，比對依 SARIF 內的 snippet，不需要重掃）。
- `summary.json` 由陣列改為 `{"findings": [...], "unreadable": [...]}`，每筆多了 `fingerprint`；讀取舊格式的程式改讀 `findings`。
- 掃描器須使用從 Git 追蹤清單建立的隔離副本；舊版直接掃工作目錄的 SARIF 不得沿用，須重跑後覆寫報告與產物。
