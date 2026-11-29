# go-vuln-scan - Architecture

Last updated: 2026-11-30

> Back to [README](../README.md)

## Overview

```mermaid
graph TB
    User[User] -->|/go-vuln-scan| SKILL[SKILL.md<br/>Orchestration]
    SKILL --> Pre[Preflight<br/>go.mod / build tags / tool install]
    Pre --> Isolate[isolate.py]
    Isolate --> Src[src copy]
    Isolate --> Go[go copy]
    Src --> SrcScan[Semgrep / Trivy / Gitleaks]
    Go --> GoScan[gosec / govulncheck]
    SrcScan --> SARIF[.doc/go-vuln-scan/timestamp/*.sarif]
    GoScan --> SARIF
    SARIF --> Summarize[summarize_sarif.py]
    Baseline[Previous Output Dir] -.-> Summarize
    Summarize --> Triage[Per-Finding Triage and Thresholds]
    Triage --> Report[report.md]
```

## Module: SKILL.md (Orchestration)

Defines scan scope, tool installation, triage criteria, and thresholds, and sequences the scripts and scanners.

```mermaid
graph TB
    subgraph SKILL.md
        Scope[1. Preflight<br/>scope, exclusions, tool check] --> Scan[2. Scan<br/>parallel]
        Scan --> Sum[3. Summarize<br/>after all tools finish]
        Sum --> Triage[4. Per-Finding Triage]
        Triage --> Gate[5. Thresholds]
        Gate --> Rep[6. Report]
        CI[7. Schedule and CI<br/>on request]
    end
    Tools[references/tools.md] --> Scan
    Tmpl[references/report-template.md] --> Rep
    Brew[brew / go install] --> Scope
```

## Module: isolate.py (Tracked-File Isolation)

Uses `git ls-files --stage -z` as the sole whitelist to build two scan inputs outside the project.

```mermaid
graph TB
    subgraph isolate.py
        LS[git ls-files --stage -z] --> Mode{mode 100644/100755?}
        Mode -->|No| Skip[Skip symlinks and submodules]
        Mode -->|Yes| Excl{In excluded dir?}
        Excl -->|Yes| Skip
        Excl -->|No| Nested{Under nested go.mod?}
        Nested -->|Yes| Skip
        Nested -->|No| Sel[Select .go and root go.mod/go.sum only]
        Sel --> CopySrc[Copy to src copy]
        Sel --> CopyGo[Copy to go copy]
        Sel --> Embed[Parse //go:embed]
        Embed --> Stub[Create empty stand-ins in go copy]
    end
    Repo[Project Root] --> LS
    CopySrc --> Out[stdout JSON<br/>copied / embed_stubs / nested_modules]
    Stub --> Out
```

## Module: summarize_sarif.py (Summary and Diff)

Reads every `.sarif` in the output directory, estimates severity, computes fingerprints, deduplicates, and drops `.gitignore` matches.

```mermaid
graph TB
    subgraph summarize_sarif.py
        Load[Read *.sarif] -->|parse error| Unread[unreadable list]
        Load --> Sev{Has security-severity?}
        Sev -->|Yes| Score[Score mapping<br/>≥9 Critical / ≥7 High / ≥4 Medium]
        Sev -->|No| Level[Estimate from level<br/>error/warning/note]
        Load --> FP[Fingerprint<br/>partialFingerprints → snippet hash → source line → line number]
        Score --> Dedup[Dedup by rule+file+fingerprint<br/>merge tool sources]
        Level --> Dedup
        FP --> Dedup
        Dedup --> Ignore[git check-ignore filter]
        Ignore --> Print[Tool x severity / list]
        Ignore --> Diff[Baseline diff<br/>new / fixed / persistent]
        Ignore --> JSON[summary.json]
    end
    Base[Baseline Dir] --> Diff
```

## Module: Scanner Layout

Each scanner targets the copy that fits its category; optional tools run only when the user supplies their resources.

```mermaid
graph LR
    subgraph src copy
        Semgrep[Semgrep<br/>p/golang]
        Trivy[Trivy fs]
        Gitleaks[Gitleaks<br/>--redact=100]
    end
    subgraph go copy GOWORK=off
        Gosec[gosec<br/>GOFLAGS=-tags]
        Govuln[govulncheck<br/>-tags]
    end
    subgraph Optional
        ZAP[ZAP<br/>needs test env URL]
        Sonar[SonarQube<br/>needs server and SONAR_TOKEN]
    end
    Semgrep --> Out[*.sarif]
    Trivy --> Out
    Gitleaks --> Out
    Gosec --> Out
    Govuln --> Out
```

## Data Flow

```mermaid
sequenceDiagram
    participant U as User
    participant A as Agent (SKILL.md)
    participant I as isolate.py
    participant S as Scanners
    participant M as summarize_sarif.py
    participant R as report.md
    U->>A: /go-vuln-scan
    A->>A: Check go.mod, build tags, tool versions
    A->>I: Project root, src copy, go copy
    I-->>A: copied / embed_stubs / nested_modules
    A->>S: Scan both copies in parallel
    S-->>A: Per-tool .sarif
    A->>A: Delete both copies
    A->>M: Output dir + --repo + --baseline
    M-->>A: Dedup list, dropped count, baseline diff
    A->>A: Read source, trace data source, judge each finding
    A->>R: Write from template, re-read to verify line numbers
    A-->>U: Report path and verdict
```

## Triage State Machine

```mermaid
stateDiagram-v2
    [*] --> Deduplicated
    Deduplicated --> Carried: persistent in baseline, code unchanged
    Deduplicated --> ReadSource: new or previously unconfirmed
    ReadSource --> High: externally reachable / tracked secret / reachable CVE
    ReadSource --> Medium: local access or specific conditions
    ReadSource --> Low: defense in depth / unreachable CVE
    ReadSource --> FalsePositive: fixed or validated source
    ReadSource --> Unconfirmed: insufficient evidence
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
