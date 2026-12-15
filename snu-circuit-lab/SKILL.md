---
name: snu-circuit-lab
description: 서울대 회로이론 및 실험(회이실)의 예비보고서·결과보고서 작성, 측정 사진·LTspice 화면 대조, 예비와 결과 통합 PDF 제작, 요청한 eTL 제출·재제출 확인에 사용한다. 논설실은 snu-logic-lab을 쓴다.
---

# 회로이론 및 실험 — Prelab / Lab Report

공통 엔진 `../snu-report-core/SKILL.md`를 먼저 읽는다. 절차·서식·문체·도구는 엔진 것이고, 아래는 이 과목에서 다른 점이다. 작업은 `courses/circuit/`, 자료는 `inbox/circuit/`.

## 시작할 때
수업 Lab 번호와 교재 실험 번호를 대조한다. 실험 중 안내를 요청하면 지금 할 문항의 회로, 소자, 측정점, 입력 설정, 남길 사진과 표의 단위를 한 번에 짚어 준다. 실험 중간에 물으면 이미 확인한 조건은 유지하고 다음 측정과 필요한 증거를 안내한다. 완료 뒤 사진 폴더를 다시 읽는다.

## 구성
**양식 자유. prelab은 교재의 "모의 실험 보고서", lab report는 "실험 보고서" 문항에 답하는 것이 전부다** (조교 답변, `references/course.md`). 논설실의 목표·요약·토론 틀을 쓰지 않는다. 교재 문항은 `ingest.py`가 쪽 번호와 함께 `requirements.yaml` 초안으로 뽑는다.

## 측정 사진과 최종본
[측정 사진과 최종 통합본 확인](references/measurement-delivery.md)을 읽고 측정 화면을 표에 연결한다. 커서 사진 전체가 요구되면 원본별로 최종 PDF에서 대조한다. 회이실 통합 제출은 예비 → 결과 순서다. 같은 Lab에서 두 종류를 각각 검토·전달한 뒤 공통 엔진의 `submission.py prepare … combined`로 단일 PDF를 만든다. 개별 편집 원본은 보존한다. 통합본 이름은 `labNN_학번_이름_예비및실험보고서.pdf`이고 `prepare`가 합친 쪽을 검토본과 픽셀 단위로 대조한다. 제출 요청이 있으면 `etl.py submit courses/circuit/labNN combined --yes`로 올린다. eTL 과제는 교재 단원 번호로 올라오므로 `meta.yaml`에 `textbook_experiment`를 둔다 (Lab05 = 15단원). 예비만 요청한 단계에서 결과보고서를 임의로 채우지 않는다.

## 도구
| 할 일 | 방법 |
|---|---|
| 회로도 | `circuit_kit.Circuit`에 schemdraw 소자(`Resistor`, `Capacitor`, `Inductor`, `SourceV`, `SourceSin`, `Ground`, `Opamp`)를 `add` (figures.md) |
| 이론값 | 노드·메시 해석, 등가 회로, 과도·주파수 응답을 sympy·numpy로 풀고 식은 기호식 → 대입 → 결과로 옮긴다 |
| LTspice | [references/ltspice.md](references/ltspice.md) — 배치 실행으로 수치 확인, computer-use로 화면 확인과 포인터 없는 그림 |
| 파형 그래프 | `spice.py plot` 또는 matplotlib 흑백 |
| 보드 선도 | `python $E/bode.py plot --tf "<전달 함수>" -p R=1k,C=100n --sim out.raw:v(out) --meas data/bode.csv --mark-3db -o figs/bode.png` — 이론(검은 실선)·LTspice(밑의 회색 띠)·측정(빈 원). 표는 `bode.py table --at 100,1k,10k` |
| 페이저도 | `python $E/bode.py phasor "V_s=1∠0" "V_R=0.8∠-37" -o figs/phasor.png` |
| 측정값 | `report/evidence.yaml`, 오차율은 `derived`. 공칭값과 실측값(1 kΩ / 0.987 kΩ)을 구분하고 실측값으로 계산했으면 실험 방법에 밝힌다 |
| 스코프 사진 보정 | [snu-lab-photo](../snu-lab-photo/SKILL.md). 판독 근거는 원본 |
| 표기 | [references/notation.md](references/notation.md) — 페이저, $j$, dB, $V_{pp}$/$V_{rms}$, 위상은 $\tan^{-1}$ + 구간 나눔 (atan2 같은 함수 이름은 빌드가 막는다) |
| 실수 | `references/mistakes.md` (ω/f 혼동, RMS·Vpp, 50 Ω 출력, 프로브 접지, SPICE `M`·`F` 접두사 …) |
