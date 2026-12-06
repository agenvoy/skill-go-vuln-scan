최종 업데이트: 2026-12-07

> [!NOTE]
> 이 README는 [SKILL](https://github.com/agenvoy/skill-readme-generate)로 생성되었습니다.<br>
> 이 스킬의 구현은 전적으로 에이전트가 생성했으며, 개발자는 입출력만 조정했습니다.

***

<p align="center">
<strong>FIVE SCANNERS, ONE TRIAGED VULNERABILITY REPORT FOR GO!</strong>
</p>

<p align="center">
<a href="../LICENSE"><img src="https://img.shields.io/github/license/agenvoy/skill-go-vuln-scan?include_prereleases&style=for-the-badge" alt="License"></a>
</p>

<p align="center">
<a href="../README.md">English</a> · <a href="./README.zh.md">繁體中文</a> · <a href="./README.ja.md">日本語</a> · <strong>한국어</strong>
</p>

***

> 5개 스캐너의 통합 SARIF, 추적 파일 격리 및 항목별 소스 코드 트리아지를 갖춘 Go 취약점 스캔 에이전트 스킬

## 목차

- [기능](#기능)
- [아키텍처](#아키텍처)
- [라이선스](#라이선스)
- [Author](#author)

## 기능

> `<skills-dir>/go-vuln-scan/`에 설치 · [문서](./doc.ko.md)

- **5개 스캐너 통합 SARIF 파이프라인** — Semgrep, gosec, govulncheck, Trivy, Gitleaks가 모두 SARIF를 출력하며, 요약 스크립트가 중복 제거와 suppression 필터링을 수행하고 누락된 도구를 자동 설치합니다.
- **Git 추적 파일만 스캔** — 추적 화이트리스트로 저장소 외부에 격리 복사본을 생성해 미추적 시크릿과 로컬 산출물을 읽지 않으며, 빈 대체 파일과 CGO 지원으로 임베드 패키지 빌드를 유지합니다.
- **항목별 소스 코드 트리아지** — 모든 검출 항목의 데이터 출처를 코드에서 추적해 규칙 이름이나 도구 심각도를 그대로 따르지 않고 높음, 중간, 낮음, 오탐, 확인 필요로 판정합니다.
- **일치 코드 기반 베이스라인 비교** — SARIF 지문과 스니펫 해시로 실행 간 동일 항목을 식별해 줄 번호 이동을 신규로 간주하지 않으며, PR 게이트는 새로 유입된 문제만 차단합니다.
- **임계치 기반 단일 보고서** — 고위험은 7일 이내, 중위험은 30일 이내 수정하고 추적된 시크릿은 즉시 병합을 차단하며, 모든 판정과 조치 추적을 하나의 보고서에 모읍니다.

## 아키텍처

> [전체 아키텍처](./architecture.ko.md)

```mermaid
graph TB
    User[사용자] -->|/go-vuln-scan| SKILL[SKILL.md<br/>흐름 제어]
    SKILL --> Isolate[isolate.py<br/>추적 파일 격리 복사본]
    Isolate --> Scanners[Semgrep / gosec / govulncheck<br/>Trivy / Gitleaks]
    Scanners --> SARIF[.sarif 파일]
    SARIF --> Summarize[summarize_sarif.py<br/>중복 제거 및 베이스라인 비교]
    Summarize --> Triage[항목별 트리아지]
    Triage --> Report[report.md]
```

## 라이선스

이 프로젝트는 [MIT LICENSE](../LICENSE) 하에 라이선스됩니다.

## Author

Just [open an issue](https://github.com/agenvoy/skill-go-vuln-scan/issues/new) to share an idea.

<a href="https://github.com/agenvoy/skill-go-vuln-scan/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=agenvoy/skill-go-vuln-scan&cache_bust=2026-12-07" alt="skill-go-vuln-scan contributors" />
</a>

***

©️ 2026 [Pardn Chiu (邱敬幃)](https://www.linkedin.com/in/pardnchiu)
