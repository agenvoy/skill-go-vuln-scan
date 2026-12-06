# go-vuln-scan - 아키텍처

최종 업데이트: 2026-12-07

> [README](./README.ko.md)로 돌아가기

## 개요

```mermaid
graph TB
    User[사용자] -->|/go-vuln-scan| SKILL[SKILL.md<br/>흐름 제어]
    SKILL --> Pre[사전 점검<br/>go.mod / 빌드 태그 / 도구 설치]
    Pre --> Isolate[isolate.py]
    Isolate --> Src[src 복사본]
    Isolate --> Go[go 복사본]
    Src --> SrcScan[Semgrep / Trivy / Gitleaks]
    Go --> GoScan[gosec / govulncheck]
    SrcScan --> SARIF[.doc/go-vuln-scan/timestamp/*.sarif]
    GoScan --> SARIF
    SARIF --> Summarize[summarize_sarif.py]
    Baseline[이전 출력 디렉터리] -.-> Summarize
    Summarize --> Triage[항목별 트리아지 및 임계치]
    Triage --> Report[report.md]
```

## Module: SKILL.md (흐름 제어)

스캔 범위, 도구 설치, 트리아지 기준과 임계치를 정의하고 스크립트와 스캐너의 실행 순서를 제어합니다.

```mermaid
graph TB
    subgraph SKILL.md
        Scope[1. 사전 준비<br/>범위·제외·도구 점검] --> Scan[2. 스캔<br/>병렬 실행]
        Scan --> Sum[3. 요약<br/>모든 도구 종료 후]
        Sum --> Triage[4. 항목별 트리아지]
        Triage --> Gate[5. 임계치 판정]
        Gate --> Rep[6. 보고서]
        CI[7. 스케줄 및 CI<br/>요청 시]
    end
    Tools[references/tools.md] --> Scan
    Tmpl[references/report-template.md] --> Rep
    Brew[brew / go install] --> Scope
```

## Module: isolate.py (추적 파일 격리)

`git ls-files --stage -z`를 유일한 화이트리스트로 사용해 프로젝트 외부에 서로 독립된 두 스캔 입력을 구성하고 `go.mod`의 로컬 `replace`를 검사합니다.

```mermaid
graph TB
    subgraph isolate.py
        Guard[경로 보호<br/>저장소 외부·고유·비중첩] --> LS[git ls-files --stage -z]
        LS --> Mode{mode 100644/100755?}
        Mode -->|아니오| Skip[심볼릭 링크 및 서브모듈 제외]
        Mode -->|예| Excl{제외 디렉터리 내부?}
        Excl -->|예| Skip
        Excl -->|아니오| Nested{중첩 go.mod 하위?}
        Nested -->|예| Skip
        Nested -->|아니오| CopySrc[모든 추적 파일을 src 복사본으로 복사]
        Nested -->|아니오| SelGo[Go/CGO/asm 및 루트 go.mod/go.sum 선택]
        SelGo --> CopyGo[go 복사본으로 복사]
        SelGo --> Embed[//go:embed 파싱]
        Embed --> Stub[go 복사본에 빈 대체 파일 생성]
        SelGo --> RepCheck[go.mod 로컬 replace 검사]
    end
    Repo[프로젝트 루트] --> Guard
    CopySrc --> Out[stdout JSON<br/>copied / go_copied / embed_stubs<br/>nested_modules / local_replaces]
    Stub --> Out
    RepCheck --> Out
```

## Module: summarize_sarif.py (요약 및 비교)

출력 디렉터리의 모든 `.sarif`를 읽어 격리 복사본 경로 정규화, suppression 제외, 심각도 추정, 지문 계산, 중복 제거 및 `.gitignore` 필터링을 수행합니다.

```mermaid
graph TB
    subgraph summarize_sarif.py
        Load[*.sarif 읽기<br/>0건 도구 유지] -->|파싱 오류| Unread[unreadable 목록]
        Load --> Supp{suppressions 있음?}
        Supp -->|예| CountSupp[건너뛰고 suppressed 집계]
        Supp -->|아니오| Norm[경로 정규화<br/>--copy-root 및 file:// 디코드]
        Norm --> Sev{security-severity 있음?}
        Sev -->|예| Score[점수 매핑<br/>≥9 Critical / ≥7 High / ≥4 Medium]
        Sev -->|아니오| Level[level에서 추정<br/>error/warning/note]
        Norm --> FP[지문<br/>정렬된 partialFingerprints → snippet 해시 → 원본 줄 → 줄 번호]
        Score --> Dedup[규칙+파일+지문 중복 제거<br/>도구 병합 및 최고 심각도 유지]
        Level --> Dedup
        FP --> Dedup
        Dedup --> Ignore[git check-ignore 필터]
        Ignore --> Print[도구 x 심각도 / 목록]
        Ignore --> Diff[베이스라인 비교<br/>신규 / 수정됨 / 지속]
        Ignore --> JSON[summary.json<br/>findings / suppressed / diff]
    end
    Base[베이스라인 디렉터리] --> Diff
```

## Module: 스캐너 배치

각 스캐너는 분류에 맞는 복사본을 대상으로 하며, 선택 도구는 사용자가 리소스를 제공한 경우에만 실행합니다.

```mermaid
graph LR
    subgraph src 복사본
        Semgrep[Semgrep<br/>--metrics=off p/golang]
        Trivy[Trivy fs<br/>--scanners vuln]
        Gitleaks[Gitleaks<br/>--redact=100]
    end
    subgraph go 복사본 GOWORK=off
        Gosec[gosec<br/>GOFLAGS=-tags]
        Govuln[govulncheck<br/>-tags]
    end
    subgraph 선택
        ZAP[ZAP<br/>테스트 환경 URL 필요]
        Sonar[SonarQube<br/>서버 및 SONAR_TOKEN 필요]
    end
    Semgrep --> Out[*.sarif]
    Trivy --> Out
    Gitleaks --> Out
    Gosec --> Out
    Govuln --> Out
```

## 데이터 흐름

```mermaid
sequenceDiagram
    participant U as 사용자
    participant A as 에이전트 (SKILL.md)
    participant I as isolate.py
    participant S as 스캐너
    participant M as summarize_sarif.py
    participant R as report.md
    U->>A: /go-vuln-scan
    A->>A: go.mod, 빌드 태그, 도구 버전, +dirty 확인
    A->>I: 프로젝트 루트, mktemp src 복사본, go 복사본
    I-->>A: copied / go_copied / embed_stubs / nested_modules / local_replaces
    A->>S: 두 복사본 병렬 스캔
    S-->>A: 도구별 .sarif
    A->>M: 출력 디렉터리 + --repo + --copy-root + --baseline
    M-->>A: 중복 제거 목록, 제외/suppressed 건수, 베이스라인 차이
    A->>A: 두 복사본 삭제(실패 시 포함)
    A->>A: 소스 읽기, 데이터 출처 추적, 항목별 판정
    A->>R: 템플릿으로 작성 후 줄 번호 재확인
    A-->>U: 보고서 경로 및 판정
```

## 트리아지 상태 머신

```mermaid
stateDiagram-v2
    [*] --> Deduplicated
    Deduplicated --> Carried: 베이스라인 지속 및 코드 미변경
    Deduplicated --> ReadSource: 신규 또는 이전 확인 필요
    ReadSource --> High: 외부 도달 가능 / 추적된 시크릿 / 호출 CVE
    ReadSource --> Medium: 로컬 접근 또는 특정 조건
    ReadSource --> Low: 심층 방어 / 미호출 CVE
    ReadSource --> FalsePositive: 고정 또는 검증된 출처
    ReadSource --> Unconfirmed: 근거 부족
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
