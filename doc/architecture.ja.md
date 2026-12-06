# go-vuln-scan - アーキテクチャ

最終更新：2026-12-07

> [README](./README.ja.md) に戻る

## 概要

```mermaid
graph TB
    User[ユーザー] -->|/go-vuln-scan| SKILL[SKILL.md<br/>フロー制御]
    SKILL --> Pre[事前チェック<br/>go.mod / ビルドタグ / ツール導入]
    Pre --> Isolate[isolate.py]
    Isolate --> Src[src コピー]
    Isolate --> Go[go コピー]
    Src --> SrcScan[Semgrep / Trivy / Gitleaks]
    Go --> GoScan[gosec / govulncheck]
    SrcScan --> SARIF[.doc/go-vuln-scan/timestamp/*.sarif]
    GoScan --> SARIF
    SARIF --> Summarize[summarize_sarif.py]
    Baseline[前回の出力ディレクトリ] -.-> Summarize
    Summarize --> Triage[個別トリアージとしきい値]
    Triage --> Report[report.md]
```

## Module: SKILL.md（フロー制御）

スキャン範囲、ツール導入、トリアージ基準、しきい値を定義し、スクリプトとスキャナーの実行順序を制御します。

```mermaid
graph TB
    subgraph SKILL.md
        Scope[1. 事前準備<br/>範囲・除外・ツール確認] --> Scan[2. スキャン<br/>並列実行]
        Scan --> Sum[3. 集計<br/>全ツール完了後]
        Sum --> Triage[4. 個別トリアージ]
        Triage --> Gate[5. しきい値判定]
        Gate --> Rep[6. レポート]
        CI[7. スケジュールと CI<br/>要求時]
    end
    Tools[references/tools.md] --> Scan
    Tmpl[references/report-template.md] --> Rep
    Brew[brew / go install] --> Scope
```

## Module: isolate.py（追跡ファイル隔離）

`git ls-files --stage -z` を唯一のホワイトリストとしてプロジェクト外に独立した 2 つのスキャン入力を構築し、`go.mod` のローカル `replace` を検査します。

```mermaid
graph TB
    subgraph isolate.py
        Guard[パス保護<br/>リポジトリ外・重複なし・非入れ子] --> LS[git ls-files --stage -z]
        LS --> Mode{mode 100644/100755?}
        Mode -->|いいえ| Skip[シンボリックリンクとサブモジュールを除外]
        Mode -->|はい| Excl{除外ディレクトリ内?}
        Excl -->|はい| Skip
        Excl -->|いいえ| Nested{ネスト go.mod 配下?}
        Nested -->|はい| Skip
        Nested -->|いいえ| CopySrc[全追跡ファイルを src コピーへ複製]
        Nested -->|いいえ| SelGo[Go/CGO/asm とルート go.mod/go.sum を選択]
        SelGo --> CopyGo[go コピーへ複製]
        SelGo --> Embed[//go:embed を解析]
        Embed --> Stub[go コピーに空の代替ファイルを作成]
        SelGo --> RepCheck[go.mod のローカル replace を検査]
    end
    Repo[プロジェクトルート] --> Guard
    CopySrc --> Out[stdout JSON<br/>copied / go_copied / embed_stubs<br/>nested_modules / local_replaces]
    Stub --> Out
    RepCheck --> Out
```

## Module: summarize_sarif.py（集計と差分）

出力ディレクトリ内のすべての `.sarif` を読み込み、隔離コピーのパス正規化、抑制除外、深刻度推定、フィンガープリント計算、重複排除、`.gitignore` 除外を行います。

```mermaid
graph TB
    subgraph summarize_sarif.py
        Load[*.sarif を読み込み<br/>0 件ツールも保持] -->|パース失敗| Unread[unreadable リスト]
        Load --> Supp{suppressions あり?}
        Supp -->|はい| CountSupp[スキップし suppressed に計上]
        Supp -->|いいえ| Norm[パス正規化<br/>--copy-root と file:// デコード]
        Norm --> Sev{security-severity あり?}
        Sev -->|はい| Score[スコア換算<br/>≥9 Critical / ≥7 High / ≥4 Medium]
        Sev -->|いいえ| Level[level から推定<br/>error/warning/note]
        Norm --> FP[フィンガープリント<br/>ソート済み partialFingerprints → snippet ハッシュ → 該当行 → 行番号]
        Score --> Dedup[ルール+ファイル+指紋で重複排除<br/>ツール統合・高い深刻度を保持]
        Level --> Dedup
        FP --> Dedup
        Dedup --> Ignore[git check-ignore フィルタ]
        Ignore --> Print[ツール x 深刻度 / 一覧]
        Ignore --> Diff[ベースライン差分<br/>新規 / 修正済み / 継続]
        Ignore --> JSON[summary.json<br/>findings / suppressed / diff]
    end
    Base[ベースラインディレクトリ] --> Diff
```

## Module: スキャナー構成

各スキャナーはカテゴリに応じたコピーを対象とし、任意ツールはユーザーがリソースを提供した場合のみ実行します。

```mermaid
graph LR
    subgraph src コピー
        Semgrep[Semgrep<br/>--metrics=off p/golang]
        Trivy[Trivy fs<br/>--scanners vuln]
        Gitleaks[Gitleaks<br/>--redact=100]
    end
    subgraph go コピー GOWORK=off
        Gosec[gosec<br/>GOFLAGS=-tags]
        Govuln[govulncheck<br/>-tags]
    end
    subgraph 任意
        ZAP[ZAP<br/>テスト環境 URL が必要]
        Sonar[SonarQube<br/>サーバーと SONAR_TOKEN が必要]
    end
    Semgrep --> Out[*.sarif]
    Trivy --> Out
    Gitleaks --> Out
    Gosec --> Out
    Govuln --> Out
```

## データフロー

```mermaid
sequenceDiagram
    participant U as ユーザー
    participant A as エージェント (SKILL.md)
    participant I as isolate.py
    participant S as スキャナー
    participant M as summarize_sarif.py
    participant R as report.md
    U->>A: /go-vuln-scan
    A->>A: go.mod・ビルドタグ・ツールバージョン・+dirty を確認
    A->>I: プロジェクトルート、mktemp src コピー、go コピー
    I-->>A: copied / go_copied / embed_stubs / nested_modules / local_replaces
    A->>S: 両コピーを並列スキャン
    S-->>A: 各ツールの .sarif
    A->>M: 出力ディレクトリ + --repo + --copy-root + --baseline
    M-->>A: 重複排除一覧、除外・suppressed 件数、ベースライン差分
    A->>A: 両コピーを削除（失敗時も含む）
    A->>A: ソース読み込み・データソース追跡・個別判定
    A->>R: テンプレートから作成し行番号を再確認
    A-->>U: レポートパスと判定結果
```

## トリアージ状態遷移

```mermaid
stateDiagram-v2
    [*] --> Deduplicated
    Deduplicated --> Carried: ベースライン継続かつコード未変更
    Deduplicated --> ReadSource: 新規または前回要確認
    ReadSource --> High: 外部到達可能 / 追跡済みシークレット / 呼び出し CVE
    ReadSource --> Medium: ローカルアクセスまたは特定条件
    ReadSource --> Low: 多層防御 / 未呼び出し CVE
    ReadSource --> FalsePositive: 固定または検証済みソース
    ReadSource --> Unconfirmed: 根拠不足
    High --> BlockMerge
    Medium --> Fix30Days
    Low --> Backlog
    BlockMerge --> [*]
    Fix30Days --> [*]
    Backlog --> [*]
    FalsePositive --> [*]
    Unconfirmed --> [*]
    Carried --> [*]
```

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
