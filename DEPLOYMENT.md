# 배포 준비 — 승인 전 운영 적용 금지

FACT: main.py에 기능 플래그를 통합했고 Procfile은 기존 `web: uvicorn main:app --host 0.0.0.0 --port $PORT`를 유지한다. Python 3.11을 기준으로 requirements.txt의 SDK/서버 의존성을 고정했다. 로컬 Windows 검증 완료, Linux Railway 빌드 및 Docker 실행은 UNVERIFIED.

## 환경변수
- 기본 안전값: AGENT_ENABLED=false. Echo 복구도 이 값으로 수행.
- 항상 보존: BOT_TOKEN, WEBHOOK_HEADER_NAME=X-Bot-Secret, WEBHOOK_HEADER_VALUE. 실제 값은 Railway 비밀변수로만 설정.
- 운영: APP_ENV=production, DEMO_MODE=off, DATA_MODE=FILE, DATA_FILE=<검증한 실제 JSON/CSV 경로>. API 모드는 현재 BLOCKED.
- LLM_PROVIDER=openai 또는 anthropic. OPENAI_API_KEY/OPENAI_MODEL 또는 ANTHROPIC_API_KEY/ANTHROPIC_MODEL 필수.
- 공급자별 *_INPUT_USD_PER_M, *_OUTPUT_USD_PER_M을 확인된 표준 단가로 지정. 미설정 시 호출하지 않음.
- LLM_FALLBACK=true는 양쪽 자격증명/모델/가격이 모두 있을 때만 사용.
- MAX_AGENT_ITERATIONS=3, MAX_LLM_CALLS=4, MAX_TOOL_CALLS=5, REQUEST_DEADLINE_SECONDS=10, TOOL_TIMEOUT_SECONDS=3, MODEL_TIMEOUT_SECONDS=5, REQUEST_COST_USD=0.02.
- 0.02는 요청별 보수적 예약 한도다. Tool schema가 크거나 fallback 모델이 비싸면 첫 호출도 거부될 수 있다. 실제 단가/입력 규모를 확인한 뒤 한도 조정. 공급자 계정 전체 지출 한도와는 별개다.

## 적용 순서
1. Claude 읽기 전용 독립 검수와 Critical/High 해소.
2. 키를 로컬 환경에 설정하고 live_probe의 $0.05 한도 테스트. 결과에서 접근·Tool Calling·토큰/비용 확인.
3. 대회 Bot API 공식 문서로 현재 callback 경로/인증/타임아웃/응답 길이를 대조. 챗봇 관리자센터의 별도 프로토콜과 혼동하지 않음.
4. 사용자에게 구체적 커밋, 변경 환경변수, 롤백 절차를 제시하여 운영 배포 승인 확보.
5. 승인 후 원하는 배포 브랜치로 배포. 최초 AGENT_ENABLED=false, health 및 Echo 확인.
6. 승인 범위 내에서 Agent true 전환 후 두 마을 검증. 실패 시 즉시 false.

원격 main 수정, Railway 배포 및 운영 웹훅 변경은 이 작업에서 수행하지 않았다. 프로세스 메모리 중복 제거이므로 단일 worker/replica만 사용하며 재시작 중 중복 전달은 가능하다. 확장 전 영속 큐 및 공유 중복 저장소가 필요하다.

## CS 전환 추가 배포 게이트
최신 상태는 CS_REVIEW.md가 우선한다. CS_AGENT_ENABLED=false, CS_LIVE_POST_APPROVED=false로 시작한다. AITOP100_ACTION_TOKEN을 비밀변수로 등록하고 CS_STATE_DIR을 영속 단일 volume 경로로 설정한다. AGENT_ENABLED=false로 구형 재고 데모를 비활성화한다.
고객 인증·정책 검토·실조회/모델/카카오 확인·전체15TC 검증 전 CS 실접수 활성화나 최종 제출을 하지 않는다. 실제 POST 테스트는 별도 사용자 승인 후 범위를 지정한다. 데이터 리셋은 이 Client에서 항상 차단된다. 공개 TC 외 ID는 현재 지원하지 않는다; 평가용 비공개 TC 지원은 공식 전달 형식과 평가 시작 확인 후 별도 변경 필요.
Echo 롤백: CS_AGENT_ENABLED=false 및 AGENT_ENABLED=false. 운영 변경은 사용자 승인 범위 안에서만 실행한다.
