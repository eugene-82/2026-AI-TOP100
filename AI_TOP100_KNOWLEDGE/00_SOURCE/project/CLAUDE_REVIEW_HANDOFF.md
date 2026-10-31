# Claude Code 독립 검수 인계

검수자는 코드를 수정하지 말고 결함과 재현 절차를 보고해 주세요. Codex가 수정/재검증을 담당합니다. 현재 Claude CLI가 PATH에 없어 독립 검수 실행 자체는 BLOCKED입니다. 이 문서는 검수 완료 증거가 아닙니다.

## 시스템 구조 (FACT)
- main.py: 기존 Echo/204/콜백 경로 보존. AGENT_ENABLED 기본 false. Agent true일 때 인증 설정 필수.
- service.py: 요청별 Provider/LLM/Agent 생성, deadline/cleanup, 사용자·채팅 간 공유 대화 상태 없음.
- providers.py/config.py: MOCK/FILE/API. production Mock 차단. API는 명세 미확보로 미구현.
- contracts.py: 별도 Pydantic 입력/출력, 구조화 ToolError, 서버 발급 evidence_id, Tool elapsed_ms.
- llm.py: OpenAI Responses / Anthropic Messages, Tool Calling, Pydantic 결정 검증. 외부 텍스트는 관찰 데이터로 전달. 자유 생성 본문을 업무 결론으로 사용하지 않음.
- agent.py: LangGraph, deterministic MockLLM, 검증 자료만 수치 계산/조건부 권고 생성, Result Pydantic, 추가 LLM 없이 Formatter.
- demo_main.py는 과거 로컬 데모 호환용이며 운영 Procfile은 main:app만 사용.

## 실제 그래프
START → intent_router → agent_decision → tool_executor → evidence_validator → agent_decision → ... → structured_finalizer → kakao_formatter → END.
인사/미확인 일반질문은 router에서 finalizer로 직행. 도구 오류/예산 초과 시 확보 근거만으로 제한 결과. recursion_limit=iterations*3+10은 그래프 superstep 제한이며 LLM 호출 한도가 아니다.
마을/초기 의도는 한국어 키워드 라우팅, SDK가 다음 도구·관계자·질문·다중 호출·종료를 선택한다. 마을명이 없는 자유문에는 마을 지정 안내를 한다. 대화 기억 없음.

## 내부 Tool 계약
| Tool | 입력 | 출력 |
|---|---|---|
| list_villages | Empty | VillagesOutput.villages |
| list_interview_targets | VillageInput.villages | TargetsOutput.targets |
| interview_person | InterviewInput.villages/person/question | InterviewOutput.person/question/answers |
| get_village_info | VillageInput | InfoOutput.villages |
| get_inventory | VillageInput | InventoryOutput.records (재고/보관/품질/물류) |
| get_sales_or_orders | VillageInput | DemandOutput.records (수요/구분/기간) |
| validate_records | RecordsInput.villages/evidence_ids | ValidationOutput.valid/errors |
| analyze_business_problem | RecordsInput | AnalysisOutput.metrics/uncertainties |

출력 공통 envelope: tool,evidence_id,source,retrieved_at,mock,elapsed_ms,data,error. 모델이 숫자를 써 넣는 분석 입력은 허용하지 않는다. Provider는 결합 레코드를 반환하지만 공개 Tool 출력은 분리된다. 목록/마을 정보는 내부 정적 카탈로그이며 실기관 조회를 뜻하지 않는다. 인터뷰 질문은 입력/출력에 보존되나 Mock 답변은 사전 정의이며 질문에 대한 실제 사람의 답변이 아니다. 계약은 실제 대회 API와 호환된다는 주장이 아니다.

## 예산/모델
공유 Ledger가 fallback/retry까지 실제 SDK 요청 수와 보수적 예약 금액을 제한. SDK 자체 retry=0. transient 오류에 한해 재시도 또는 fallback 1회, auth/validation 오류는 재시도 없음. 요청별 누적 reservation은 실패/timeout에도 반환하지 않는다. usage가 반환되면 잘못된 출력에도 사용량 기록. 과금 표준 단가는 환경변수; 가격/토큰 상한 기반 추정이므로 공급자 청구서의 강제 지출 상한이 아니다.
SDKLMM max_output=512, 입력 UTF-8 bytes+4096 framing 예약, 입력 상한 40000. reasoning 모델은 이 작은 출력 한도에서 불완전 종료할 수 있으며 안전하게 오류 처리. 실제 모델별 tuning은 live 검증 전 미확정.

## 환경/검증 명령
.env.example 및 DEPLOYMENT.md 참조. `python -m pytest -q`, `python -m ruff check .`, `python -m compileall -q main.py demo_main.py village_demo tests`, `python -m pip check`, `python -m village_demo.benchmark`, `python -m village_demo.live_probe`.
현재 로컬 검증 결과는 REVIEW.md. Uvicorn HTTP 테스트는 실제 loopback 서버를 띄우되 카카오 송신은 대역 사용. 실키 없음으로 실제 LLM 호출은 0. Docker와 Claude 실행파일 없음. Linux/Railway 빌드 미검증.

## 핵심 검수 체크리스트
- [ ] 기존 Echo/인증/204/콜백 회귀 및 malformed JSON 처리
- [ ] Tool 데이터 분리와 근거 ID/중복/단위/NaN/누락 검증
- [ ] 실제 SDK request schema 및 model ID/권한/가격/live_probe 확인
- [ ] retry/fallback/timeout에도 SDK 호출 수·예약 예산 초과 없음
- [ ] prompt injection이 도구 인자 범위/수치/식품 안전 결론에 영향 주는지 공격 테스트
- [ ] 사용자별 상태 격리 및 생산환경 Mock 차단
- [ ] API 토큰, 사용자 원문, 콜백 실패 body 로그 노출 없음
- [ ] 실제 카카오 공식 프로토콜·제한시간·길이 확인
- [ ] 재시작·다중 worker에서 중복/유실, 합산 비용 위험 검토
- [ ] P7은 사용자 승인 전 금지

## 알려진 위험
Critical 운영 차단: 실대회 Adapter 없음, 실제 모델 접근 및 카카오 end-to-end 미검증. High: 인메모리 중복제거/비영속 작업, 요청 간 합산 비용 한도 없음, 파일 provenance 자기선언, 규칙 기반 라우팅 범위. 큰 CSV는 1MB에서 차단하고 스레드에서 읽지만 timeout은 스레드의 OS 파일 접근 자체를 강제 종료하지 않는다.

## CS 최신 검수 추가 항목
CS_REVIEW.md를 우선 읽는다. cs_agent/{client,models,typed_methods,policy,state,tools,agent,service}를 검수한다.
- 공식41개 operation/50개 schema와 생성 결과 대조, reset 차단.
- TC·고객·대상·정책·확인 digest·permit 모두 일치해야 실제 접수 가능.
- 다른 고객 원문이 LLM 입력 또는 답변에 들어가기 전 차단되는지 확인.
- 외부정책 파일0건인 상태에서 어떤 POST도 허용되지 않는지 공격 테스트.
- 15 초기응대 테스트를 전체모범처리 성공으로 오인하지 않기.
-500자/10건, 실제 네트워크0건, SQLite의 단일volume/개인정보/호출회계 한계 검토.
- 실전 계정 인증 연결과 인터뷰 정책이 확보되지 않아 운영 승인은 보류 상태.
