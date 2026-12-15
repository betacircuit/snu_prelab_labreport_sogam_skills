# Codex 실행 흐름

현재 호스트가 Codex일 때만 읽는다. Claude 실행 문서는 함께 읽지 않는다.
과목 스킬과 공통 엔진의 서식·작업 순서·검사 기준을 따른다. 한 과제는 같은 버전의 엔진으로 끝낸다. 문서 도구가 제공하는 기본 디자인으로 변경하지 않는다.

## 호스트 도구
| 단계 | Codex에서 쓰는 것 |
|---|---|
| 엔진 경로 | 설치된 스킬 목록의 실제 `SKILL.md` 경로 기준. 바로가기면 대상을 먼저 해석한다. 사용자 설치는 과목 스킬과 같은 부모(`~/.agents/skills`)의 `snu-report-core/scripts`, 저장소 작업이면 루트의 `snu-report-core/scripts`. `/mnt/skills`, `~/.claude`를 가정하지 않는다 |
| 설치·갱신 | `bootstrap.py --agent codex --yes`. 스킬만은 `--skills-only` (`~/.agents/skills`로 복사). Claude 플러그인·Claude 앱 설정은 바꾸지 않는다. 네트워크·설치 권한은 현재 세션 규칙을 따른다 |
| 의존성 확인 | `load_workspace_dependencies` 도구가 있으면 그것으로 Python·문서 도구의 실제 경로를 확인한다. 없으면 `bootstrap.py --agent codex --check` |
| 문서 도구 | Codex documents 스킬이 있으면 읽고 렌더링·검증에만 쓴다 |
| 렌더링 | documents 스킬 렌더러가 있으면 `quality.py render 파일.docx --renderer <render_docx.py 절대 경로>`. Windows에 Word가 있으면 `--word`, LibreOffice는 `--soffice <실행 파일>` |
| 쪽 이미지 읽기 | `view_image` 같은 실제 이미지 읽기 도구로 `page-N.png`를 한 장씩 연다. 작은 글자·수식·장비 숫자는 잘라 낸 확대본으로 다시 본다 |
| LTspice 화면 | 제공된 computer-use 스킬을 읽고 그 도구로 (관찰 → 한 동작 → 재관찰). Windows 플러그인의 `node_repl` + `@oai/sky`와 브라우저용 `cua_repl`은 별개이며, 브라우저 도구의 native apps 비활성 문구만 보고 Windows computer-use가 없다고 판단하지 않는다. 상세는 과목 스킬의 LTspice 문서 |
| MATLAB·Vivado | 제공된 Computer Use로 대상 프로젝트·최종 저장본을 열고 실행 결과와 촬영본을 확인한다. 사용자가 요청한 단계까지만 진행한다 |
| 파일 전달 | 최종 파일의 실제 절대 경로 링크 |
| eTL 제출·확인 | [eTL 절차](submission.md) 3절의 `etl.py`를 셸에서 실행한다 (로그인 창은 사용자가 직접). 첨부만이거나 `etl.py`가 막히면 현재 탭을 제어할 브라우저 도구를 먼저 확인하고, 첨부가 지원되지 않으면 설치된 Computer Use로 같은 창의 파일 선택기를 조작한다 (4절) |

Claude의 도구 이름·플러그인 명령을 요구하지 않는다.

PowerShell에서는 절대 경로를 인자별로 인용한다. 기전연의 직접 실행·촬영을 요청받으면 [작성 지침](../../snu-em-hw/references/hw-writing.md)에 맞춰 최종 코드 저장 → MATLAB 실행 → 실제 컬러 화면 촬영 순으로 진행한다. 프로그램이 출력하지 않은 화면을 그려 넣지 않는다.

Windows 네이티브 조작은 설치된 Computer Use 스킬의 초기화·관찰·확인 지침을 먼저 읽는다. 브라우저에서 파일 선택기 제어를 지원하지 않아도 네이티브 창을 확인한다. 반대로 네이티브 앱을 쓸 수 없어도 연결된 브라우저의 파일 첨부 기능을 확인한다. 화면을 읽은 뒤 한 동작씩 실행하고 대화상자·업로드 결과를 다시 관찰한다.

## eTL 브라우저 경로의 파일 선택과 재다운로드 (etl.py를 못 쓸 때)

브라우저가 아래 기능을 제공하면 현재 도구의 파일 업로드 문서를 읽고 다음 순서로 실행한다. `tab`은 화면에서 확인한 과제 탭, `uploadControl`은 해당 과제의 실제 파일 입력 또는 연결된 버튼, `verifiedPath`는 직전 검사에서 얻은 절대 경로다. 선택 자체가 전송일 수 있으므로 [제출 절차](submission.md)의 권한·제출처 확인을 먼저 마친다.

```js
const pending = tab.playwright.waitForEvent("filechooser", {timeout: 10000});
await uploadControl.click();
const picker = await pending;
await picker.setFiles([verifiedPath]);
```

선택기를 기다리는 동작을 클릭보다 먼저 등록한다. 첨부 목록을 다시 읽고 이름·크기·개수가 맞는지 확인한다. 선택기가 뜨지 않았을 때는 첨부 상태와 열린 대화상자를 먼저 살핀다. 네이티브 선택기가 이미 열렸으면 다시 클릭하지 않고 그 창에서 이어 간다.

접수 상세에 원본 다운로드가 있으면 `download` 이벤트도 클릭 전에 기다리기 시작한다. 지원되는 경우 결과 객체의 `path()`로 새 경로를 확인하고 `submission.py check … --downloaded`에 넘긴다. 이 기능이 없는 호스트에서는 제공되는 파일 저장 도구를 따른다. 로컬 검사가 성공해도 eTL의 실제 접수 상태는 화면에서 별도로 확인한다.
