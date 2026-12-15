# SNU 전기정보공학부 과제 스킬

## 작업 선택
| 요청 | 읽을 스킬 |
|---|---|
| 논설실 prelab·결과보고서 | `snu-logic-lab/SKILL.md` |
| 회이실 prelab·결과보고서 | `snu-circuit-lab/SKILL.md` |
| 기전연 MATLAB 과제 | `snu-em-hw/SKILL.md` (실험 보고서가 아니다) |
| 오실로스코프·계측기 사진 보정 | `snu-lab-photo/SKILL.md` |
| 첫 사용·설치 안내 | `snu-report-core/references/getting-started.md` |
| 기존 과제 업로드·제출·재제출·확인 | `snu-report-core/references/submission.md`(`etl.py`)와 해당 과목 지침 |
| 스킬 개선·코드 검토·설치 수정 | 요청된 스킬과 코드. 학생 프로필 초기화/과제 작성은 하지 않는다 |

과목 스킬이 공통 엔진 `snu-report-core/SKILL.md`로 안내한다. 공통 기준과 과목 기준을 읽되 실행 도구는 실제 호스트에 맞춘다.

## AI 실행 분기
- **Codex**: `snu-report-core/references/runtime-codex.md`. 설치·갱신은 `bootstrap.py --agent codex`. Claude 플러그인·Claude 앱 설정을 수정하지 않는다.
- **Claude**: `CLAUDE.md`와 `snu-report-core/references/runtime-claude.md`. 설치·갱신은 `bootstrap.py --agent claude`. Codex 설정을 수정하지 않는다.
- 호스트가 둘 다 설치됐다는 이유로 두 흐름을 실행하지 않는다. 둘 다 설치해 달라는 요청에는 `--agent all`을 쓴다.

`.agents/skills`(Codex), `.claude/skills`(Claude)는 각 AI의 작은 진입 문서다. 실제 규칙·코드는 맨 위 `snu-*` 폴더가 원본이고, 두 AI는 같은 원본으로 같은 기능을 한다. 진입 문서는 Windows의 symlink 설정 없이도 탐색할 수 있는 실제 폴더로 유지한다.
- 진입 문서의 frontmatter(name, description)는 원본 `SKILL.md`와 똑같이 둔다. 원본 description을 고치면 두 진입 문서도 함께 고친다.
- 원본에 `agents/openai.yaml`(Codex UI 정보)이 있으면 `.agents/skills/<스킬>/agents/`에 같은 파일을 둔다.
- 호스트와 관계없는 규칙은 `snu-report-core/SKILL.md` "호스트와 관계없이 같은 것"에 둔다. `runtime-claude.md`·`runtime-codex.md`는 같은 단계 표("호스트 도구")를 갖고 칸의 도구만 다르다. 한쪽에 단계를 더하면 다른 쪽에도 더한다.
- 위 세 가지는 `tests/test_human_voice.py`의 `HostParityTests`가 확인한다.

## 보고서 완료 기준
- 원문 문항·실험 범위·수치의 근거를 먼저 확인한다. 측정·관찰·실행 결과를 지어내지 않는다.
- 회로도는 그림 검사와 회로 검증을, 원고/결과물은 오탈자 검사를 거친다. 과제 범위가 미확정이거나 자료가 빠졌으면 초안으로 명시한다.
- `build.py` 성공만으로 완료하지 않는다. `requirements.yaml` 대응 검사 → 실제 전달 DOCX 렌더링 → 모든 쪽 이미지 읽기 → `quality.py review` → `quality.py deliver`를 거친다.
- 제출 파일은 `submission.py prepare`와 `check`로 확인한다. 제출 요청이 있으면 `etl.py submit … --yes`로 올리고 재다운로드 대조·영수증까지 확인한다. 첨부만 요청했거나 `etl.py`를 쓸 수 없을 때는 호스트의 브라우저·Computer Use 절차를 따른다.
- 최종 DOCX는 검토한 파일과 같아야 한다. 수정 후 다시 렌더링한다. 문서 내용/레이아웃 검증이 불가능한 부분은 사용자에게 밝힌다.
- 스킬 공개 저장소에 개인정보·교재·측정 사진·사용자 보고서를 올리지 않는다. `profile.yaml`, `courses/`, `inbox/`, `out/`는 git 제외다.

## 저장소 수정
- 작업 브랜치는 `featurejwon`이다. 새 이름의 브랜치를 만들지 않는다.
- 코드 변경은 `python -m unittest discover -s tests -v`, 스킬 frontmatter 검증, 변경 파일 검토를 마친다.
- 스킬 파일을 바꿔 push할 때마다 `.claude-plugin/marketplace.json`의 version 두 곳을 올린다. Claude Code 플러그인은 버전이 같으면 새 커밋을 받지 않는다 (`bootstrap.py --check`가 버전 차이로 남긴다).
- 이 저장소 변경은 완료 후 `main`에도 반영한다. 원격이 앞서 있거나 다른 변경이 있으면 먼저 확인하며 강제 push하지 않는다.
- 수업 원자료·첨부 보고서는 로컬 검토에만 쓴다. 공개 테스트에는 가상 자료만 사용한다.
