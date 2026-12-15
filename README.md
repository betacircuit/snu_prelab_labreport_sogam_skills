# 서울대 전기정보공학부 과제 스킬

논설실·회이실·기전연의 자료를 확인하고 편집용 Word 문서와 과목별 제출 파일을 만듭니다. 요청하면 `etl.py`가 eTL 과제를 찾아 제출하고, 접수된 파일을 다시 받아 같은 파일인지 대조한 영수증까지 남깁니다 (Claude·Codex 같음). 로그인은 처음 한 번 열리는 브라우저 창에서 본인이 합니다.

**[처음 쓰는 분을 위한 튜토리얼](snu-report-core/references/getting-started.md)** · [설치](#설치) · [제출 파일 검사와 eTL 절차](snu-report-core/references/submission.md)

| 과목 | 준비할 자료 | 기본 제출 파일 |
|---|---|---|
| 논설실 | 가이드·슬라이드, 결과보고서는 측정값·사진·영상·코드 | 예비와 결과 각각 PDF |
| 회이실 | 교재 문항·공지, 측정표·회로·스코프 사진 | 예비 다음에 결과가 이어지는 PDF 한 개 |
| 기전연 | 실습 PDF·최신 스켈레톤·풀이·MATLAB 컬러 화면 | 보고서 PDF와 `HW번호.m` 두 개만 담은 ZIP |

현재 과제 공지가 우선입니다. 편집 원본을 보존하며 측정값이나 실제 실행 화면을 지어내지 않습니다.

## 설치

처음이라면 아래 요청을 Codex에 붙여 넣으세요. Python 3.10 이상과 Git이 필요합니다. Windows에서는 Python 3.12로 테스트했습니다.

```text
https://github.com/betacircuit/snu_prelab_labreport_sogam_skills 를 내 홈의 .snu-skills에 설치해 줘.
같은 저장소가 이미 있으면 로컬 수정은 보존하고 git pull --ff-only로 갱신해 줘.
저장소에서 python snu-report-core/scripts/bootstrap.py --agent codex --no-ltspice --yes 를 실행해 줘.
같은 옵션에서 --yes를 --check로 바꿔 확인하고 Word나 LibreOffice로 PDF를 만들 수 있는지도 알려 줘.
아직 과제 작성이나 제출은 하지 마.
```

회이실에서 LTspice와 관련 MCP도 설치하려면 `--no-ltspice`를 빼세요. LibreOffice가 필요하면 `--preview`를 추가하세요. Computer Use, MATLAB, Vivado와 eTL 로그인은 이 설치 명령에 포함되지 않습니다. eTL 로그인은 첫 제출 때 `etl.py login` 창에서 본인이 합니다. 스킬을 설치한 뒤 새 대화에서 과제 폴더를 엽니다.

<details>
<summary>직접 설치하거나 기존 스킬 갱신하기</summary>

Windows PowerShell에서 처음 설치할 때 실행합니다.

```powershell
git clone https://github.com/betacircuit/snu_prelab_labreport_sogam_skills "$HOME/.snu-skills"
$E = "$HOME/.snu-skills/snu-report-core/scripts"
python "$E/bootstrap.py" --agent codex --no-ltspice --yes
python "$E/bootstrap.py" --agent codex --no-ltspice --check
```

이미 설치했다면 같은 저장소에서 아래 명령으로 스킬만 갱신합니다. pull이 실패하면 먼저 로컬 수정과 원격 차이를 확인하세요.

```powershell
git -C "$HOME/.snu-skills" pull --ff-only
if ($LASTEXITCODE -eq 0) {
    python "$HOME/.snu-skills/snu-report-core/scripts/bootstrap.py" --agent codex --skills-only --yes
    python "$HOME/.snu-skills/snu-report-core/scripts/bootstrap.py" --agent codex --skills-only --check
}
```

Codex 설치 위치는 `~/.agents/skills`입니다. `--skill-root`로 위치를 지정할 수 있습니다. 설치본에 직접 수정한 스킬 파일이 있다면 갱신 전에 백업하세요.

</details>

<details>
<summary>Claude Code와 저장소에서 바로 쓰는 방법</summary>

Claude Code는 설치 명령에서 `--agent claude`를 사용하거나 다음 플러그인을 설치하세요. 두 호스트를 다 쓰려는 경우에만 `--agent all`을 지정합니다.

```text
/plugin marketplace add betacircuit/snu_prelab_labreport_sogam_skills
/plugin install snu-reports@snu-ece-skills
```

설치 없이 저장소를 직접 쓰려면 저장소의 `AGENTS.md` 또는 `CLAUDE.md`와 해당 과목의 `SKILL.md`를 읽고 별도 과제 폴더에서 작업하도록 요청하세요. 호스트별 도구는 [Codex](snu-report-core/references/runtime-codex.md)와 [Claude](snu-report-core/references/runtime-claude.md) 지침을 따릅니다.

</details>

## 첫 과제

설치 후 Codex에서 `$snu-report-core`를 선택해 “처음이야. 필요한 자료와 예시를 알려 줘”라고 요청해도 됩니다.

1. 과제 폴더에서 수업 자료를 첨부하거나 파일 위치를 알려 주세요. 첫 작성 때 이름·학번, 실험 과목은 조 번호를 묻습니다. 필수 정보는 로컬에 저장합니다.
2. 아래처럼 어디까지 할지 한 문장으로 알려 주세요. 사진·영상, 문항 범위, 최신 공지와 정정 사항, 수식·표·문체, 실제 제출 파일을 함께 확인합니다.
3. 검토한 결과는 `out/logic/`, `out/circuit/`, `out/em/`에서 찾을 수 있습니다. `out/drafts/`는 검토 전 초안입니다.

> 논설실 Lab03 결과보고서를 작성해 줘. 측정 사진과 영상까지 확인해서 PDF만 준비해 줘.

> 회이실 Lab03 예비와 결과를 한 PDF로 만들고 eTL에 제출해 줘. 접수된 파일과 시각도 확인해 줘.

> 기전연 실습 3 최신 스켈레톤에 맞춰 코드를 수정·실행하고 컬러 화면을 찍어 줘. 보고서와 ZIP을 검토한 뒤 eTL에 다시 제출해 줘.

“제출용 파일”은 로컬 작업입니다. “첨부만”과 “최종 제출”은 구분합니다. **이미 낸 파일 확인만 요청하면 새 시도를 만들지 않습니다.** 브라우저에서 파일 선택이 안 되면 Codex가 Computer Use에서 같은 창을 확인합니다. 로그인과 도구가 요구하는 확인은 본인이 진행해야 할 수 있습니다.

## 검증과 기여

- [공통 엔진](snu-report-core/SKILL.md)에서 문항과 필수 그림을 대조하고 `build.py --final` → `quality.py render` → 전 쪽 확인 → `review` → `deliver` 순으로 작업합니다.
- [제출 파일 검사](snu-report-core/references/submission.md)에서 `submission.py prepare`로 첨부할 파일을 정하고 `check`로 변경 여부를 재검사합니다. 이 명령은 네트워크에 접근하지 않습니다.
- `etl.py submit <과제 폴더> <종류>`는 아무것도 보내지 않고 대상 과제·마감·파일 해시를 보여 주고, `--yes`일 때만 업로드·제출·재다운로드 대조를 합니다. 세션은 `~/.snu-etl/`에만 둡니다.
- 공개 저장소에는 개인정보, 수업 원문, 측정 사진, 실제 과제 파일을 올리지 않습니다. 테스트는 가상 자료로 `python -m unittest discover -s tests -v`를 실행합니다.

## 저장소 구조 (스킬을 고칠 때)

```
snu-logic-lab/      논설실 — SKILL.md(작업 순서) + course.yaml(과목명·파일명) + references/(course.md 규칙, mistakes.md 실수)
snu-circuit-lab/    회이실 — 같은 구성 + references/ltspice.md
snu-lab-photo/      오실로스코프 사진 — 원근·반사광·대비·선명도 보정, 원본 대조
snu-em-hw/          기전연 — 같은 구성 + templates/hw.md
snu-report-core/    공통 엔진: 세 과목이 같이 쓰는 서식·문체·검사·빌드
├── SKILL.md        작업 순서와 "문서와 고칠 곳"
├── references/     format, writing, figures, proofreading, mistakes …
├── scripts/        build.py, proof.py, circuit_kit.py, mcode.py …
└── templates/      style.yaml (서식은 여기 한 곳), 원고 뼈대, reference.docx
AGENTS.md           공통 안내와 Codex 분기 (CLAUDE.md는 Claude 분기를 추가)
```
과목 것은 그 과목 폴더를 열면 바로 있다. 세 과목 공통(서식, 문체, 검사)만 `snu-report-core/`에 있다.
`.claude/skills`, `.agents/skills`는 호스트별 진입 문서다. Windows에서 symlink가 텍스트 파일로 내려오는 문제를 피하도록 실제 폴더를 쓴다.
