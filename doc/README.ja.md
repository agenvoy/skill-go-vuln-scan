最終更新：2026-12-07

> [!NOTE]
> この README は [SKILL](https://github.com/agenvoy/skill-readme-generate) によって生成されました。<br>
> この skill の実装はすべてエージェントによって生成され、開発者は入出力の調整のみを行っています。

***

<p align="center">
<strong>FIVE SCANNERS, ONE TRIAGED VULNERABILITY REPORT FOR GO!</strong>
</p>

<p align="center">
<a href="../LICENSE"><img src="https://img.shields.io/github/license/agenvoy/skill-go-vuln-scan?include_prereleases&style=for-the-badge" alt="License"></a>
</p>

<p align="center">
<a href="../README.md">English</a> · <a href="./README.zh.md">繁體中文</a> · <strong>日本語</strong> · <a href="./README.ko.md">한국어</a>
</p>

***

> 5 つのスキャナーによる統合 SARIF、追跡ファイル隔離、個別ソースコードトリアージを備えた Go 脆弱性スキャン用エージェントスキル

## 目次

- [機能](#機能)
- [アーキテクチャ](#アーキテクチャ)
- [ライセンス](#ライセンス)
- [Author](#author)

## 機能

> `<skills-dir>/go-vuln-scan/` にインストール · [ドキュメント](./doc.ja.md)

- **5 つのスキャナーを統合する SARIF パイプライン** — Semgrep、gosec、govulncheck、Trivy、Gitleaks がすべて SARIF を出力し、集計スクリプトが重複排除・抑制フィルタリングを行い、不足ツールを自動インストールします。
- **Git 追跡ファイルのみをスキャン** — 追跡ホワイトリストからリポジトリ外に隔離コピーを作成し、未追跡のシークレットやローカル生成物を読み取らず、空の代替ファイルと CGO 対応で埋め込みパッケージのビルドを維持します。
- **個別ソースコードトリアージ** — 各検出をコード内のデータソースまで追跡し、ルール名やツールの深刻度をそのまま採用せず、高・中・低・誤検知・要確認として判定します。
- **一致コードベースのベースライン差分** — SARIF フィンガープリントやスニペットハッシュで実行間の同一検出を識別し、行番号のずれを新規扱いせず PR ゲートでは新規問題のみをブロックします。
- **しきい値駆動の単一レポート** — 高リスクは 7 日以内、中リスクは 30 日以内、追跡済みシークレットは即座にマージをブロックし、判定と修正追跡を 1 つのレポートに集約します。

## アーキテクチャ

> [詳細アーキテクチャ](./architecture.ja.md)

```mermaid
graph TB
    User[ユーザー] -->|/go-vuln-scan| SKILL[SKILL.md<br/>フロー制御]
    SKILL --> Isolate[isolate.py<br/>追跡ファイル隔離コピー]
    Isolate --> Scanners[Semgrep / gosec / govulncheck<br/>Trivy / Gitleaks]
    Scanners --> SARIF[.sarif ファイル]
    SARIF --> Summarize[summarize_sarif.py<br/>重複排除とベースライン差分]
    Summarize --> Triage[個別トリアージ]
    Triage --> Report[report.md]
```

## ライセンス

本プロジェクトは [MIT LICENSE](../LICENSE) の下でライセンスされています。

## Author

Just [open an issue](https://github.com/agenvoy/skill-go-vuln-scan/issues/new) to share an idea.

<a href="https://github.com/agenvoy/skill-go-vuln-scan/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=agenvoy/skill-go-vuln-scan&cache_bust=2026-12-07" alt="skill-go-vuln-scan contributors" />
</a>

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
