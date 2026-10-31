# AI_TOP_100 — 두 마을 LangGraph Agent

신규 공식 정책 수집·CS Agent 조회 연결은 [knowledge/official/README.md](knowledge/official/README.md)를 참고하세요. 원본·해시·조항·TC 연결·미해결 검토를 보존했으며 기존 카카오톡/Railway 운영 설정은 변경하지 않았습니다.

기존 `POST /webhook`와 Echo를 보존하며 `AGENT_ENABLED=true`로 Agent를 선택합니다. 기본 OFF입니다. 기존 `Procfile`의 `main:app` 그대로 실행합니다.

## 로컬 실행
```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-demo.lock.txt
$env:DEMO_MODE='on'
.\.venv\Scripts\python -m village_demo '두 마을의 문제를 비교해 줘'
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
```
CLI는 명시적 Mock 데모입니다. 운영 설정을 사용하는 진입점은 `main:app`입니다. `.env.example`은 설명용 템플릿이며 앱이 자동 로드하지 않습니다. 환경변수로 설정하세요.

## 웹훅 Mock 데모
개발 환경에서 `AGENT_ENABLED=true`, `DEMO_MODE=on`, `DATA_MODE=MOCK`, `LLM_PROVIDER=mock`, `WEBHOOK_HEADER_NAME=X-Bot-Secret`, `WEBHOOK_HEADER_VALUE=<로컬 비밀값>` 설정 후 `uvicorn main:app --host 127.0.0.1 --port 8001` 실행. 실제 콜백은 기존 BOT_TOKEN 및 토큰을 사용하므로 자동 테스트는 모두 전송을 대역으로 치환합니다.

## 데이터
MOCK: 개발 환경+DEMO_MODE만 허용. FILE: DATA_FILE 필수, JSON/CSV 최대 1MB. API: 명세 미확보로 명시적 오류. 운영에서 가짜 데이터로 대체하지 않습니다.
JSON 스키마: `{"mock":false,"records":[...]}`. Record 필드는 `village,item,stock,demand,age,unit,age_unit,demand_kind`, 선택 필드는 `sales_period,quality,logistics`. CSV는 동일 필드와 `mock` 열을 사용하며 모든 행에 true 또는 false를 명시합니다. 기록의 mock 선언을 사실 여부 인증으로 해석하지 마세요.

## 실제 모델
OpenAI 공식 Responses SDK / Anthropic 공식 Messages SDK를 사용합니다. 모델명과 가격은 환경변수 필수이며 코드 기본 모델은 없습니다. 설정 없는 실제 호출은 실패 처리합니다. `python -m village_demo.live_probe`는 키가 없으면 BLOCKED로 종료합니다. 실제 실행은 LIVE_TEST_ENABLED=true 추가, 최대 생성 호출 2회, 합계 $0.05 보수적 예약 예산입니다. 재시도 없이 모델 접근 조회 및 최소 Tool Calling만 검사합니다.

근거: [OpenAI Function Calling](https://developers.openai.com/api/docs/guides/function-calling), [Terra 모델](https://developers.openai.com/api/docs/models/gpt-6.1-terra), [Claude Tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview), [Claude 모델](https://platform.claude.com/docs/en/models/overview).
2026-10-31 조회 문서상 Terra ID는 `gpt-6.1-terra`, 표준 입력/출력 가격은 $1/$5 per million. Claude 후보 `claude-sonnet-5-5`는 $2/$10 per million. 해당 계정 접근은 미검증입니다. 가격 설정은 실행 전 공식 페이지에서 재확인하세요.

배포는 [DEPLOYMENT.md](DEPLOYMENT.md), 장애 대응은 [RUNBOOK.md](RUNBOOK.md), 검수는 [CLAUDE_REVIEW_HANDOFF.md](CLAUDE_REVIEW_HANDOFF.md)를 참고하세요.

## 실전 CS 전환 — 이전 데모와 구분
최신 결과는 [CS_REVIEW.md](CS_REVIEW.md). 실제 목적은 온라인몰 CS이며 재고 최적화 시나리오는 회귀용 예제일 뿐이다.
CS_AGENT_ENABLED=true가 CS 진입점이고 AGENT_ENABLED는 구형 데모용이다. 실전 환경에서는 AGENT_ENABLED=false를 유지한다. 액션 토큰은 AITOP100_ACTION_TOKEN, 실접수 기본 차단은 CS_LIVE_POST_APPROVED=false. .state에 SQLite를 저장하므로 운영에서는 영속 볼륨과 접근 통제가 필요하다.
정책 자료는 knowledge/interviews.json(현재0건). 전체 공개 TC 성공은 아직0/15이며 초기 보호응대15/15를 구분한다. Typed Client 41개·공식모델50개는 Stub 검증만 완료했다.
