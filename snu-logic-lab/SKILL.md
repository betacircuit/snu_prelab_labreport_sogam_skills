---
name: snu-logic-lab
description: 서울대 논리설계 및 실험(논설실)의 prelab·lab report 작성, Vivado·사진·영상 등 문항 근거 대조, 종류별 PDF 제작, 요청한 eTL 제출·재제출 확인에 사용한다. 회이실은 snu-circuit-lab을 쓴다.
---

# 논리설계 및 실험 — Prelab / Lab Report

공통 엔진 `../snu-report-core/SKILL.md`를 먼저 읽는다. 절차·서식·문체·도구는 엔진 것이고, 아래는 이 과목에서 다른 점이다. 작업은 `courses/logic/`, 자료는 `inbox/logic/`.

## 실험 범위와 증거
- 공지·가이드북·슬라이드를 대조해 이번 문항과 허용 소자, 지정한 게이트·제공 모듈·직접 그릴 부분을 적는다. 지난 보고서에서는 구성과 문체만 참고한다. 제외를 요청한 항목과 필수 문항이 충돌하면 차이를 알린다.
- 사진·영상·손그림·코드·Vivado 프로젝트를 함께 확인한다. 영상에서 실제 상태가 바뀌는 시점은 원본 파일과 시각으로 기록한다. 파형·상태표는 실제 관찰과 예측을 구분한다. 손그림을 요청하면 축, 기준 에지, 상태 전이, 그릴 위치를 안내한다.
- 구현·검증·촬영 요청이 있으면 제공된 원본을 보존하고 작업 사본에서 허용된 단계까지만 진행한다. Vivado는 호스트의 Computer Use로 대상 프로젝트, 소스, 실행 결과를 확인한다. 비트스트림만으로 원본 HDL이나 보드 동작을 추정하지 않는다. 필요한 증거는 문항별로 대조한다.
- 결과보고서 회로는 조가 실제로 꾸민 회로다 (공통 [labreport.md](../snu-report-core/references/labreport.md) 2절). 칩 계열은 사진의 칩 인쇄(74HC08N, 74LS00 …)로 정하고, 74HC면 본문에 TTL 전압 기준을 쓰지 않는다. 실제 설계에 쓰지 않은 방법(K-map, 드모르간)을 설계 과정으로 쓰지 않는다.
- 예비와 결과는 각각 `prelab`과 `report`로 검토·전달한다. 제출 요청 시 [eTL 절차](../snu-report-core/references/submission.md)의 `etl.py submit courses/logic/labNN prelab|report --yes`로 해당 PDF를 각각 올린다.

## 이 과목만의 것
| 항목 | 내용 |
|---|---|
| 실수 | `references/mistakes.md` (NOR/XOR, 7402 핀, 전원 핀, K-map 순서, 지연 기준점 …) |
| 수업 규칙 (Lab00) | `references/course.md` — 마감, 파일명, lab report 필수 항목(목표·요약·토론) |
| 부품 | 74xx (7400, 7402, 7404, 7408, 7411, 7432, 7486). 74LS·74HC 계열은 사진의 칩 인쇄로 확인. 핀 배치 엔진의 `references/ic-pinouts.yaml`, 배선표 `pinmap.py` |
| 측정 | 오실로스코프 전파 지연 (입력·출력 50% 교차), 전이 방향은 출력 기준 $t_{PLH}$ / $t_{PHL}$ |
| 도구 | `logic.py`(진리표, 간소화, K-map), `pinmap.py`, `circuit_kit.py`, `timing.py`, `scope.py` |
| MUX·decoder·latch·flip-flop | `c.block("MUX4" / "DEC3" / "DFF" …)`, 순차 회로는 `c.verify_seq`·`state_table`·`timing` (figures.md "블록과 순차 회로") |
| 지난 작업 | 작업 폴더의 `courses/logic/lab*/` 중 이미 낸 보고서 — 있으면 구성과 문체의 기준 |
| 사용자 본인 문체 | `profile.yaml`의 `style_samples` |
