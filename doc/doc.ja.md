# go-vuln-scan - ドキュメント

最終更新：2026-12-07

> [README](./README.ja.md) に戻る

## 前提条件

- `SKILL.md` スキルを読み込み、シェルコマンドを実行できるエージェントハーネス
- Python 3.9 以上（スクリプトで `str.removeprefix` を使用）
- Git（対象プロジェクトは追跡済みのルート `go.mod` を持つ Git リポジトリであること）
- Go ツールチェーン（gosec・govulncheck のインストールと対象モジュールのビルド用）
- Homebrew（Semgrep・Trivy・Gitleaks のインストール用）
- ネットワーク接続：Semgrep ルール `p/golang`、govulncheck 脆弱性データベース、Trivy 脆弱性データベースの取得に必要
- 任意：ZAP（テスト環境 URL が必要）、SonarQube（サーバーと `SONAR_TOKEN` が必要）

## インストール

`<skills-dir>` は利用中のハーネスがスキャンするスキルディレクトリです。

### GitHub からクローン

```bash
git clone https://github.com/agenvoy/skill-go-vuln-scan.git \
    <skills-dir>/go-vuln-scan
```

### 手動インストール

以下のファイルを `<skills-dir>/go-vuln-scan/` に配置します：

```
go-vuln-scan/
├── SKILL.md                    # スキル定義とスキャンワークフロー
├── CHANGELOG.md                # 破壊的変更
├── LICENSE
├── references/
│   ├── tools.md                # ツールコマンド、隔離および除外ルール
│   └── report-template.md      # レポートテンプレート
└── scripts/
    ├── isolate.py              # 追跡ファイル隔離コピーの生成
    └── summarize_sarif.py      # SARIF 集計、重複排除、ベースライン差分
```

### スキャナー

不足しているツールは実行時にスキルが自動インストールしますが、事前に手動インストールすることもできます：

```bash
brew install semgrep trivy gitleaks
go install github.com/securego/gosec/v2/cmd/gosec@latest
go install golang.org/x/vuln/cmd/govulncheck@latest
```

gosec と govulncheck は `$(go env GOPATH)/bin` に配置され、`PATH` に含まれない場合はスキルがフルパスで実行します。

## 設定

### 環境変数

| 変数 | 必須 | 説明 |
|------|------|------|
| `SONAR_TOKEN` | いいえ | SonarQube トークン。サーバー指定時のみ使用し、コマンドやファイルには書き込まない |
| `GOWORK` | — | gosec と govulncheck 実行時に `off` を強制し、ローカルの `go.work` が隔離コピー外へ参照するのを防ぐ |
| `GOFLAGS` | いいえ | ビルドタグが必要な場合に `GOFLAGS=-tags=<tags>` として gosec へ渡す |
| `CGO_ENABLED` | いいえ | CGO に依存するプロジェクトで設定に応じて有効化（例：`CGO_ENABLED=1`） |
| `GOPRIVATE` | いいえ | オフラインや権限不足でビルドできないプライベートモジュールはレポートの未カバーに記載 |

### Build Tag と CGO

スキルは最初に対象プロジェクトの CLAUDE.md、makefile、CI 設定を読み取り、必要なビルドタグと `CGO_ENABLED`（例：`-tags fts5`、`CGO_ENABLED=1`）を特定します。タグを付与しない場合、タグ付きファイルが解析されなかったり、モジュールのコンパイルに失敗して govulncheck が出力を得られなくなったりします。`go_copy` には `.c`、`.h`、`.cc`、`.cpp`、`.cxx`、`.hh`、`.hpp`、`.s`、`.S`、`.syso` の CGO・アセンブリファイルも含まれます。

### 固定除外ディレクトリ

`.claude`、`node_modules`、`vendor`、`.git`、`.doc`、`.idea`、`.vscode`、`dist`、`build`、およびネストされた `go.mod` を持つサブモジュール。未追跡ファイルと `.gitignore` 一致ファイルはスキャンされず、レポートには `.gitignore` 除外件数のみを記載してファイル名は出力しません。追跡済みファイルは `.gitignore` ルールに一致しても `src_copy` に含めてスキャンします。

## 使い方

### 基本

Go プロジェクトのルートで実行します：

```
/go-vuln-scan
```

スキルはツールの確認とインストール → `mktemp -d` によるリポジトリ外隔離コピーの作成 → 5 つのスキャナーによる SARIF 出力 → 集計 → 個別トリアージ → しきい値判定 → レポート出力を順に実行し、最後に両コピーを削除します。作業ツリーに未コミットの変更がある場合、レポート見出しのコミットに `+dirty` が付与されます。出力先：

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

### 前回スキャンとの比較

2 回目以降の実行では前回の出力ディレクトリをベースラインとして使用し、レポートに新規・修正済み・継続の項目を出力します。コードとデータソースが変わっていない継続項目は前回の判定を引き継ぎ、新規および要確認の項目は常に再トリアージします。

### CI の設計

```
/go-vuln-scan design a scanning CI for this repo
```

スキルは GitHub Actions と GitLab CI のどちらを対象にするか確認した上で段階的に構成します：Pre-commit に Gitleaks、PR に Semgrep・gosec・govulncheck（新規のみブロック）、メインラインビルドに Trivy image と SonarQube、日次／週次に ZAP と全体 SCA 再スキャン。

### スクリプトの手動実行

隔離コピーを作成します（プロジェクトディレクトリ外で、互いに重複・入れ子にならないパスであること）：

```bash
SRC_COPY=$(mktemp -d)
GO_COPY=$(mktemp -d)
# src_copy と go_copy を構築し、go.mod のローカル replace を検査
python3 -I <skills-dir>/go-vuln-scan/scripts/isolate.py \
    "$PWD" "$SRC_COPY" "$GO_COPY"
# {"copied": 48, "go_copied": 42, "embed_stubs": 3, "nested_modules": [], "local_replaces": []}
```

SARIF を集計してベースラインと比較します：

```bash
D=.doc/go-vuln-scan/$(date +%Y%m%d%H%M)
# --copy-root を指定して隔離コピーの絶対パス接頭辞を除去
python3 -I <skills-dir>/go-vuln-scan/scripts/summarize_sarif.py "$D" \
    --repo "$PWD" \
    --copy-root "$SRC_COPY" \
    --copy-root "$GO_COPY" \
    --baseline .doc/go-vuln-scan/202611010900 \
    --json "$D/summary.json" \
  || echo "summarize failed: $?" >&2
```

## インターフェースリファレンス

### Slash Command

| コマンド | 説明 |
|----------|------|
| `/go-vuln-scan` | 作業ディレクトリの Go プロジェクトをスキャンしレポートを生成 |
| `/go-vuln-scan` + URL | 指定したテスト環境 URL に対して ZAP も実行（本番環境や未許可ターゲットは禁止） |
| `/go-vuln-scan` + CI 要件 | GitHub Actions または GitLab CI のスキャン設定を生成 |

### スキャナー

| カテゴリ | ツール | 対象 | 出力 |
|----------|--------|------|------|
| SAST | Semgrep（`--metrics=off --config p/golang`） | src コピー | `semgrep.sarif` |
| SAST (Go) | gosec（`GOWORK=off`） | go コピー | `gosec.sarif` |
| SCA (Go) | govulncheck（`GOWORK=off`） | go コピー | `govulncheck.sarif`（stderr は `govulncheck.err` に保存） |
| SCA | Trivy fs（`--scanners vuln`） | src コピー | `trivy-fs.sarif` |
| Secrets | Gitleaks（`--redact=100`） | src コピー | `gitleaks.sarif` |
| 品質 | SonarQube | サーバーが必要 | 任意 |
| DAST | ZAP | テスト環境 URL | 任意、ネイティブ JSON |

終了コードが 0 以外であっても通常は「検出あり」を意味するため、`.sarif` の生成とパース可否で成否を判定します。同一 CVE では実際に呼び出される脆弱性のみを報告する govulncheck を優先します。

### isolate.py

```
python3 -I isolate.py <repo> <src_copy> <go_copy>
```

| 引数 | 説明 |
|------|------|
| `repo` | プロジェクトルート |
| `src_copy` | 除外ディレクトリとネストモジュール外の全追跡通常ファイル（コミット済み `.env`、設定ファイル、ツール無視ファイルを含む）。`repo` 外に配置 |
| `go_copy` | 追跡済みの Go・CGO・アセンブリファイル、ルート `go.mod`/`go.sum`、`//go:embed` リソースの空の代替ファイル。`repo` 外に配置 |

stdout は JSON 形式で `copied`（`src_copy` のコピー数）、`go_copied`（`go_copy` のコピー数）、`embed_stubs`（生成した代替ファイル数）、`nested_modules`（スキップしたサブモジュール）、`local_replaces`（`go.mod` 内のローカル `replace` パス）を返します。通常ファイル（mode `100644`/`100755`）のみをコピーし、シンボリックリンクは追跡しません。エラー：

| メッセージ | 原因 |
|------------|------|
| `[Invalid] <dir>: copy must be outside the repo` | コピー先がプロジェクト自体または配下にある |
| `[Invalid] src_copy and go_copy must be distinct, non-nested directories` | 2 つのコピー先が同一または入れ子になっている |
| `[Not found] <repo>/go.mod: tracked root go.mod is required` | ルートに追跡済みの `go.mod` が存在しない |

### summarize_sarif.py

```
python3 -I summarize_sarif.py <dir> [--repo <root>] [--copy-root <dir> ...] [--baseline <dir>] [--json <path>]
```

| 引数 | デフォルト | 説明 |
|------|------------|------|
| `dir` | — | `*.sarif` を含む出力ディレクトリ |
| `--repo` | `.` | プロジェクトルート。相対パス化と `git check-ignore` フィルタに使用 |
| `--copy-root` | `[]` | 複数指定可。SARIF 内の隔離コピー絶対パスをリポジトリ相対パスへ正規化 |
| `--baseline` | — | 前回の出力ディレクトリ。新規／修正済み／継続の差分を有効化 |
| `--json` | — | `findings`、`unreadable`、`suppressed`、`excluded_gitignore`、および任意の `diff` を出力 |

`findings` の各要素は `rule`、`path`、`line`、`fingerprint`、`severity`、`tools`、`message` を持ち、`--baseline` 指定時は `status`（`new`/`persisted`）も含みます。検出 0 件のツールもツール別集計に含まれ、`suppressions` を持つ SARIF 項目はスキップされて `suppressed` に計上されます。重複キーのマージでは高い深刻度を採用します（同水準では非推定値を優先）。フィンガープリントの優先順位：ソート済み SARIF `partialFingerprints`（`"requires login"` を除外）→ 空白除去後の `snippet.text` の SHA-256 → ソースコード該当行 → 行番号。`security-severity` がない場合は level から推定し（`error`→High、`warning`→Medium、`note`→Low）、出力に `~` を付記します。

### トリアージ判定としきい値

| 判定 | 基準 | 対応 |
|------|------|------|
| 高 | 外部または低権限から到達可能なコマンド実行・認証情報漏洩・境界バイパス、追跡済みシークレット、呼び出される CVE | マージをブロック、7 日以内に修正 |
| 中 | ローカルアクセスや特定条件が必要、完全性・検証の欠如 | 30 日以内に修正 |
| 低 | 多層防御、コード品質、未呼び出しの CVE | バックログ |
| 誤検知 | データソースが固定または検証済みでルール条件が不成立 | 誤検知テーブルに記載 |
| 要確認 | 根拠が不十分 | 不足している根拠を明記 |
| Secrets（追跡済み） | `-p` を付けず `git log --all --oneline -S <prefix>` で履歴確認 | 常にブロック、直ちにローテーション |

### レポート構成

`report.md` は `references/report-template.md` に準拠します：サマリー（判定結果、`.gitignore` と `suppressed` を含む件数、範囲とツールバージョン、未カバーツール、前回差分）→ 高／中／低リスク（`status` 列付き）→ 要確認 → 誤検知 → 除外済み（`.gitignore` は件数のみでファイル名非記載）→ 例外一覧 → 修正追跡 → 備考（`isolate.py` 出力）。該当なしのセクションは空欄にせず「なし」と記載し、シークレットの平文は出力しません。例外一覧と修正追跡にはユーザー提供データのみを記載します。

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
