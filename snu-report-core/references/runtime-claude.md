# Claude 실행 흐름

현재 호스트가 Claude Code 또는 Claude 앱일 때만 읽는다. Codex 실행 문서는 함께 읽지 않는다.
과목 스킬과 공통 엔진의 서식·작업 순서·검사 기준을 따른다. 한 과제는 같은 버전의 엔진으로 끝낸다. 문서 도구가 제공하는 기본 디자인으로 변경하지 않는다.

## 호스트 도구
| 단계 | Claude에서 쓰는 것 |
|---|---|
| 엔진 경로 | Claude가 알려 준 스킬 base directory 옆의 `snu-report-core/scripts`. 저장소 작업이면 루트의 `snu-report-core/scripts`. 작업 폴더의 `.snu-engine`이 다른 엔진을 가리키면 최신 커밋 쪽 하나로 정한다 |
| 설치·갱신 | `bootstrap.py --agent claude --yes`. 스킬만은 `--skills-only` (Claude Code 플러그인 marketplace 갱신·설치). Claude 앱 MCP는 LTspice 설치·등록을 요청받았을 때만. Codex 설정은 바꾸지 않는다 |
| 의존성 확인 | `bootstrap.py --agent claude --check` |
| 문서 도구 | Claude의 docx 스킬이 있으면 읽고 렌더링·검증에만 쓴다. `/mnt/skills/public/docx` 같은 경로는 실제로 있을 때만 쓴다 |
| 렌더링 | docx 스킬 렌더러가 있으면 `quality.py render 파일.docx --renderer <render_docx.py 절대 경로>`. Windows에 Word가 있으면 `--word`, LibreOffice는 `--soffice <실행 파일>` |
| 쪽 이미지 읽기 | 파일 읽기(Read) 도구로 `page-N.png`를 한 장씩 연다. 작은 글자·수식·장비 숫자는 잘라 낸 확대본으로 다시 본다 |
| LTspice 화면 | Claude의 computer-use 도구(관찰 → 한 동작 → 재관찰). LTspice MCP는 보조. 상세는 과목 스킬의 LTspice 문서 |
| MATLAB·Vivado | 현재 환경의 화면 조작 도구로 대상 프로젝트·최종 저장본과 실제 결과를 확인한다. 사용자가 요청한 단계까지만 진행한다 |
| 파일 전달 | 현재 Claude 환경의 첨부 방식(데스크톱 앱의 파일 보내기 등) + 실제 절대 경로 |
| eTL 제출·확인 | [eTL 절차](submission.md) 3절의 `etl.py`를 Bash로 실행한다 (로그인 창은 사용자가 직접). 첨부만이거나 `etl.py`가 막히면 Claude in Chrome의 파일 업로드 도구 또는 computer-use로 4절을 따른다. 도구가 없으면 검토 파일과 남은 조작을 알린다 |

Codex의 도구 이름·UI 명령을 요구하지 않는다.

백그라운드 작업이나 하위 에이전트의 완료 알림을 받으면 그 알림에 답만 하고 멈추지 않는다. 사용자가 맡긴 산출물(원고·빌드·검토·제출)이 남아 있으면 이어서 끝낸다.
