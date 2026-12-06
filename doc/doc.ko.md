# go-vuln-scan - 문서

최종 업데이트: 2026-12-07

> [README](./README.ko.md)로 돌아가기

## 사전 요구 사항

- `SKILL.md` 스킬을 로드하고 셸 명령을 실행할 수 있는 에이전트 하네스
- Python 3.9 이상(스크립트에서 `str.removeprefix` 사용)
- Git(대상 프로젝트는 추적된 루트 `go.mod`가 있는 Git 저장소여야 함)
- Go 툴체인(gosec, govulncheck 설치 및 대상 모듈 빌드용)
- Homebrew(Semgrep, Trivy, Gitleaks 설치용)
- 네트워크 연결: Semgrep 규칙 `p/golang`, govulncheck 취약점 데이터베이스, Trivy 취약점 데이터베이스 조회에 필요
- 선택 사항: ZAP(테스트 환경 URL 필요), SonarQube(서버와 `SONAR_TOKEN` 필요)

## 설치

`<skills-dir>`는 사용 중인 하네스가 스캔하는 스킬 디렉터리입니다.

### GitHub에서 클론

```bash
git clone https://github.com/agenvoy/skill-go-vuln-scan.git \
    <skills-dir>/go-vuln-scan
```

### 수동 설치

다음 파일을 `<skills-dir>/go-vuln-scan/` 아래에 배치합니다:

```
go-vuln-scan/
├── SKILL.md                    # 스킬 정의 및 스캔 워크플로
├── CHANGELOG.md                # 주요 변경 사항
├── LICENSE
├── references/
│   ├── tools.md                # 도구 명령, 격리 및 제외 규칙
│   └── report-template.md      # 보고서 템플릿
└── scripts/
    ├── isolate.py              # 추적 파일 격리 복사본 생성
    └── summarize_sarif.py      # SARIF 요약, 중복 제거, 베이스라인 비교
```

### 스캐너

누락된 도구는 실행 시 스킬이 자동 설치하며, 원하면 미리 수동으로 설치할 수 있습니다:

```bash
brew install semgrep trivy gitleaks
go install github.com/securego/gosec/v2/cmd/gosec@latest
go install golang.org/x/vuln/cmd/govulncheck@latest
```

gosec과 govulncheck은 `$(go env GOPATH)/bin`에 설치되며, 해당 경로가 `PATH`에 없으면 스킬이 전체 경로로 실행합니다.

## 설정

### 환경 변수

| 변수 | 필수 | 설명 |
|------|------|------|
| `SONAR_TOKEN` | 아니오 | SonarQube 토큰. 서버가 제공될 때만 사용하며 명령이나 파일에 기록하지 않음 |
| `GOWORK` | — | gosec과 govulncheck 실행 시 `off`로 강제해 로컬 `go.work`가 격리 복사본 밖을 참조하지 않도록 차단 |
| `GOFLAGS` | 아니오 | 빌드 태그가 필요할 때 `GOFLAGS=-tags=<tags>`로 gosec에 전달 |
| `CGO_ENABLED` | 아니오 | 프로젝트가 CGO를 사용할 때 설정에 따라 활성화(예: `CGO_ENABLED=1`) |
| `GOPRIVATE` | 아니오 | 오프라인이나 권한 부족으로 빌드에 실패한 비공개 모듈은 보고서의 미적용 항목에 기록 |

### Build Tag 및 CGO

스킬은 먼저 대상 프로젝트의 CLAUDE.md, makefile, CI 설정을 읽어 필요한 빌드 태그와 `CGO_ENABLED`(예: `-tags fts5`, `CGO_ENABLED=1`)를 찾습니다. 태그를 전달하지 않으면 태그된 파일이 분석되지 않거나 모듈 컴파일이 실패해 govulncheck 출력이 생성되지 않습니다. `go_copy`에는 `.c`, `.h`, `.cc`, `.cpp`, `.cxx`, `.hh`, `.hpp`, `.s`, `.S`, `.syso` 같은 CGO 및 어셈블리 파일도 포함됩니다.

### 고정 제외 디렉터리

`.claude`, `node_modules`, `vendor`, `.git`, `.doc`, `.idea`, `.vscode`, `dist`, `build` 및 중첩 `go.mod`가 있는 하위 모듈. 미추적 파일과 `.gitignore` 일치 파일은 스캔하지 않으며, 보고서에는 파일명 없이 `.gitignore` 제외 총건수만 기록합니다. 추적된 파일은 `.gitignore` 규칙과 일치하더라도 `src_copy`에 포함되어 스캔됩니다.

## 사용법

### 기본

Go 프로젝트 루트에서 실행합니다:

```
/go-vuln-scan
```

스킬은 도구 확인 및 설치 → `mktemp -d`로 저장소 외부에 격리 복사본 생성 → 5개 스캐너로 SARIF 출력 → 요약 → 항목별 트리아지 → 임계치 적용 → 보고서 작성 순으로 실행한 뒤 두 복사본을 삭제합니다. 작업 트리에 커밋되지 않은 변경이 있으면 보고서 헤더의 커밋 해시에 `+dirty`가 붙습니다. 결과 경로:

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

### 이전 스캔과 비교

이후 실행에서는 직전 출력 디렉터리를 베이스라인으로 사용해 신규·수정됨·지속 항목을 보고합니다. 코드와 데이터 출처가 변하지 않은 지속 항목은 이전 판정을 유지하고, 신규 및 확인 필요 항목은 항상 다시 트리아지합니다.

### CI 설계

```
/go-vuln-scan design a scanning CI for this repo
```

스킬은 GitHub Actions와 GitLab CI 중 대상을 먼저 확인한 뒤 단계별로 구성합니다: Pre-commit에 Gitleaks, PR에 Semgrep·gosec·govulncheck(신규 항목만 차단), 메인라인 빌드에 Trivy image와 SonarQube, 일간/주간에 ZAP과 전체 SCA 재스캔.

### 스크립트 수동 실행

격리 복사본 생성(프로젝트 디렉터리 외부여야 하며 서로 동일하거나 중첩될 수 없음):

```bash
SRC_COPY=$(mktemp -d)
GO_COPY=$(mktemp -d)
# src_copy와 go_copy를 생성하고 go.mod의 로컬 replace 지시문 검사
python3 -I <skills-dir>/go-vuln-scan/scripts/isolate.py \
    "$PWD" "$SRC_COPY" "$GO_COPY"
# {"copied": 48, "go_copied": 42, "embed_stubs": 3, "nested_modules": [], "local_replaces": []}
```

SARIF 요약 및 베이스라인 비교:

```bash
D=.doc/go-vuln-scan/$(date +%Y%m%d%H%M)
# --copy-root로 격리 복사본의 절대 경로 접두사 제거
python3 -I <skills-dir>/go-vuln-scan/scripts/summarize_sarif.py "$D" \
    --repo "$PWD" \
    --copy-root "$SRC_COPY" \
    --copy-root "$GO_COPY" \
    --baseline .doc/go-vuln-scan/202611010900 \
    --json "$D/summary.json" \
  || echo "summarize failed: $?" >&2
```

## 인터페이스 레퍼런스

### Slash Command

| 명령 | 설명 |
|------|------|
| `/go-vuln-scan` | 작업 디렉터리의 Go 프로젝트를 스캔하고 보고서 생성 |
| `/go-vuln-scan` + URL | 지정한 테스트 환경 URL에 대해 ZAP도 함께 실행(운영 환경 및 미승인 대상 금지) |
| `/go-vuln-scan` + CI 요청 | GitHub Actions 또는 GitLab CI 스캔 설정 생성 |

### 스캐너

| 분류 | 도구 | 대상 | 출력 |
|------|------|------|------|
| SAST | Semgrep(`--metrics=off --config p/golang`) | src 복사본 | `semgrep.sarif` |
| SAST (Go) | gosec(`GOWORK=off`) | go 복사본 | `gosec.sarif` |
| SCA (Go) | govulncheck(`GOWORK=off`) | go 복사본 | `govulncheck.sarif`(stderr는 `govulncheck.err`에 저장) |
| SCA | Trivy fs(`--scanners vuln`) | src 복사본 | `trivy-fs.sarif` |
| Secrets | Gitleaks(`--redact=100`) | src 복사본 | `gitleaks.sarif` |
| 품질 | SonarQube | 서버 필요 | 선택 |
| DAST | ZAP | 테스트 환경 URL | 선택, 네이티브 JSON |

0이 아닌 종료 코드는 보통 "검출 있음"을 의미하므로 `.sarif` 파일 생성과 파싱 가능 여부로 성패를 판단합니다. 동일 CVE는 실제 호출되는 취약점만 보고하는 govulncheck 결과를 우선합니다.

### isolate.py

```
python3 -I isolate.py <repo> <src_copy> <go_copy>
```

| 인자 | 설명 |
|------|------|
| `repo` | 프로젝트 루트 |
| `src_copy` | 제외 디렉터리와 중첩 모듈 밖의 모든 추적 일반 파일(커밋된 `.env`, 설정 파일, 도구 무시 파일 포함). `repo` 외부여야 함 |
| `go_copy` | 추적된 Go/CGO/어셈블리 파일, 루트 `go.mod`/`go.sum`, `//go:embed` 리소스용 빈 대체 파일. `repo` 외부여야 함 |

stdout은 JSON으로 `copied`(`src_copy` 파일 수), `go_copied`(`go_copy` 파일 수), `embed_stubs`(생성된 대체 파일 수), `nested_modules`(건너뛴 하위 모듈), `local_replaces`(`go.mod`의 로컬 `replace` 경로)를 출력합니다. 일반 파일(mode `100644`/`100755`)만 복사하며 심볼릭 링크는 따라가지 않습니다. 오류:

| 메시지 | 원인 |
|--------|------|
| `[Invalid] <dir>: copy must be outside the repo` | 복사 경로가 프로젝트와 같거나 내부에 있음 |
| `[Invalid] src_copy and go_copy must be distinct, non-nested directories` | 두 복사본 경로가 같거나 중첩됨 |
| `[Not found] <repo>/go.mod: tracked root go.mod is required` | 루트에 추적된 `go.mod`가 없음 |

### summarize_sarif.py

```
python3 -I summarize_sarif.py <dir> [--repo <root>] [--copy-root <dir> ...] [--baseline <dir>] [--json <path>]
```

| 인자 | 기본값 | 설명 |
|------|--------|------|
| `dir` | — | `*.sarif`가 들어 있는 출력 디렉터리 |
| `--repo` | `.` | 프로젝트 루트. 상대 경로 변환과 `git check-ignore` 필터링에 사용 |
| `--copy-root` | `[]` | 반복 지정 가능. SARIF의 격리 복사본 절대 경로를 저장소 상대 경로로 정규화 |
| `--baseline` | — | 이전 출력 디렉터리. 신규/수정됨/지속 비교 활성화 |
| `--json` | — | `findings`, `unreadable`, `suppressed`, `excluded_gitignore` 및 선택적 `diff` 출력 |

`findings`의 각 항목은 `rule`, `path`, `line`, `fingerprint`, `severity`, `tools`, `message`를 포함하며, `--baseline` 지정 시 `status`(`new`/`persisted`)도 추가됩니다. 검출이 0건인 도구도 도구별 통계에 표시되며, `suppressions`가 포함된 SARIF 항목은 건너뛰고 `suppressed`에 집계됩니다. 중복 키 병합 시 더 높은 심각도를 유지합니다(동일 등급은 비추정값 우선). 지문 우선순위: 정렬된 SARIF `partialFingerprints`(`"requires login"` 제외) → 공백 제거한 `snippet.text`의 SHA-256 → 원본 소스 줄 → 줄 번호. `security-severity`가 없으면 level에서 추정하며(`error`→High, `warning`→Medium, `note`→Low) 출력에 `~`를 표시합니다.

### 트리아지 판정 및 임계치

| 판정 | 기준 | 조치 |
|------|------|------|
| 높음 | 외부 또는 낮은 권한으로 도달 가능한 명령 실행·자격 증명 유출·경계 우회, 추적된 시크릿, 호출되는 CVE | 병합 차단, 7일 이내 수정 |
| 중간 | 로컬 접근이나 특정 조건 필요, 무결성·검증 누락 | 30일 이내 수정 |
| 낮음 | 심층 방어, 코드 품질, 미호출 CVE | 백로그 |
| 오탐 | 데이터 출처가 고정되거나 검증되어 규칙 조건이 성립하지 않음 | 오탐 표에 기재 |
| 확인 필요 | 근거 부족 | 부족한 근거 명시 |
| Secrets(추적됨) | `-p` 없이 `git log --all --oneline -S <prefix>`로 이력 확인 | 항상 차단, 즉시 로테이션 |

### 보고서 구조

`report.md`는 `references/report-template.md`를 따릅니다: 요약(판정, `.gitignore` 및 `suppressed` 포함 건수, 범위 및 도구 버전, 미적용 도구, 이전 스캔 대비 차이) → 높음/중간/낮음 위험(`status` 열 포함) → 확인 필요 → 오탐 → 제외됨(`.gitignore`는 파일명 없이 총건수만 기재) → 예외 목록 → 조치 추적 → 비고(`isolate.py` 출력). 항목이 없는 섹션은 "없음"으로 기재하며 시크릿 평문은 출력하지 않습니다. 예외 목록과 조치 추적에는 사용자가 제공한 데이터만 기록합니다.

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
