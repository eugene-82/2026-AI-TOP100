# Claude 실전 CS Agent — 구현·검증 보고

기준: 2026-10-31 KST · 브랜치 `feat/claude-production-agent` (로컬 git worktree `../2026-AI-TOP100-claude`)
Codex 브랜치 `feat/village-langgraph-demo`와 그 작업 디렉터리, 운영 Railway, 원격 GitHub는 **변경하지 않았다**. push·배포·Action API POST/reset·최종 제출은 실행하지 않았다.

## 1. 결과 요약
| 항목 | 상태 |
|---|---|
| 실제 LLM 연결 | Anthropic Messages API 네이티브 Tool Calling 구현(기본 `claude-opus-5-5`, effort `low`, system·tools 프롬프트 캐싱, 이미지 URL 입력). OpenAI Chat Completions 대안 포함. **실키가 없어 실제 호출 0회** |
| Action API Tool Calling | 41개 중 38개 노출(API-09/13/14·reset 차단; API-13은 서버 내부 회원 특정 전용). 평면화 스키마, 병렬 실행 |
| 고객 인증·정책 검증 | 인입 계정(채널 로그인 표시) → API-13 + 전화 끝4자리로 회원 특정, 주문 귀속은 API-07로 확인, 모든 개인 조회·접수 서버측 가드 |
| LangGraph 최적화 | prepare(회원 특정+주문 귀속+배송 선조회) → agent ⇄ tools(병렬) → finalize. 로컬 오버헤드 턴당 ~47ms(Mock 측정) |
| 카카오 SimpleText | 응답 1개 말풍선, UTF-16 480자 상한, 마크다운 제거 |
| 공개 TC 15개 | **Mock 검증 15/15 통과**(스크립트 모델 + 가짜 Action API). 실제 모델 판단·실제 API 검증은 0/15(자격증명 없음) |
| 지식 업데이트 | 지식 데이터/코드 분리, mtime 핫리로드, `knowledge/updates/` 드롭인 |

## 2. 테스트 결과 — 실제 외부 호출과 Mock 구분
```
python -m pytest -q          → 316 passed (Codex 기존 282 + 신규 34)
python -m ruff check .       → All checks passed (AI_TOP100_KNOWLEDGE 데이터 스냅샷은 lint 제외)
python tools/run_public_tc_live.py → BLOCKED (LIVE_TEST_ENABLED·키 없음), exit 2
```
| 구분 | 횟수 |
|---|---|
| 실제 LLM API 호출 | **0** (ANTHROPIC_API_KEY/OPENAI_API_KEY 미설정) |
| 실제 Action API GET | **0** (AITOP100_ACTION_TOKEN 미설정) |
| 실제 Action API POST / reset | **0 / 0** |
| 실제 카카오 콜백 | **0** |
| Mock: 가짜 Action API(httpx MockTransport) + ScriptedChat | 신규 34개 테스트 전부 |

Mock 15 TC 테스트가 검증하는 것: 공식 모범 처리의 도구 순서를 스크립트 모델이 요청했을 때 가드·그래프가 올바른 대상에만 호출하고 잘못된 호출(타인 주문, 미등록 쿠폰, 결제액 초과 환불, 시 단위 주소, 다른 결제건)을 차단하는지, 응답 형식·상태 유지가 맞는지. **실제 모델이 그 순서를 스스로 고르는지는 검증하지 않았다.** 이것이 다음 단계의 핵심 검증이다.

픽스처 값(주문번호 100100003 등)은 TC 상황 문장을 바탕으로 만든 테스트용 값이며 실제 Action API 데이터가 아니다.

## 3. Codex 구현 대비 개선점
| Codex 구현 | 문제 | Claude 구현 |
|---|---|---|
| 인증이 항상 `UNVERIFIED`로 고정 | 개인 조회·접수가 원천 불가 → 공개 TC 0/15 구조. 조합 규정 제2조②·제8조③은 "채널이 로그인 세션으로 인증해 표시한 인입 계정"을 시스템 인증으로 명시 | case metadata의 인입 계정을 케이스당 1회 바인딩(이후 메시지로 교체 불가), API-13+전화 끝4자리(동명이인 구분)로 회원 특정. 주문은 API-07 귀속 확인 후에만 |
| `PUBLIC_TCS` 화이트리스트를 ActionClient가 강제 | 평가 때는 **비공개 TC ID**가 온다 → 평가 전부 실패 | 형식만 검증(`[A-Z]-\d{2}(-[a-z])?`), 유효성은 서버 판단(`EvalActionClient`) |
| 정책 게이트가 `interviews.json`(0건)의 reviewed 정책 필요 | 어떤 POST도 불가 | 정책 판단은 LLM+플레이북·규정 원문, 서버는 대상 귀속·금액·코드·주소 등 검증 가능한 조건만 강제 |
| `확인 abcd1234` 다이제스트 재입력 요구 | 말풍선 수 증가, 평가 시나리오와 불일치 | 고객의 명시적 선택 후 바로 접수(플레이북 규칙) |
| 매 턴 `evidence={}`로 초기화 | 다중 턴에서 확인한 주문·배송이 사라짐 | 케이스 상태(본인 주문/배송/결제/접수)를 SQLite에 유지 |
| `inspect_message` 정규식이 전화번호·지명 포함 메시지 차단 | L-05(현금영수증 번호), L-03(성남시 주소) 정상 요청을 차단 | 차단 정규식 제거. 개인정보 보호는 출력 정제(phone/address/recipient 등 제거)와 귀속 가드로 |
| 최종 텍스트에 "접수되었" 포함 시 "접수하지 않았다"로 덮어씀 | 실제 접수 후에도 거짓 안내 | 접수번호가 있을 때만 접수 안내(도구 결과 기반) |
| village_demo의 JSON 결정 어댑터 재사용, max_output 512 | 네이티브 Tool Calling 아님, 캐싱 없음 | Anthropic 네이티브 tool_use 루프, thinking 블록 그대로 재전송, 캐싱 |
| 공개 TC 15 "초기 응대"만 검증 | 전체 흐름 0/15 | 15개 TC 전체 다중 턴 흐름 Mock 검증 |
| 지식이 코드 상수·고정 경로 | Gemini 업데이트 반영에 코드 수정 필요 | 플레이북·규정·인터뷰·드롭인 파일 핫리로드 |
| 이미지/음성 미지원 | | 이미지는 허용 CDN URL만 Claude 비전 입력, 음성은 선택적 OpenAI 전사(`CS_TRANSCRIBE=openai`) |

재사용: Codex의 OpenAPI 기반 Typed Client·Pydantic 모델 41/50, CallLimiter(60초/100회·누적 3000회·429 Retry-After), 공식 문서·조항 지식, 기존 웹훅·Echo·테스트 전부.

## 4. 구조
- `claude_agent/case.py` case metadata(TC·인입 계정·상담일·미디어) 파싱, 영업일 계산
- `claude_agent/guard.py` 권한 가드: 회원ID 자동 주입(모델 지정 불가), 주문/배송/결제/로트 귀속, 타 고객 신고 내용 비공개(건수만), 환불액≤결제액, 쿠폰은 API-20 확인 코드 또는 지식의 CARE*만, 상세주소 요구, LANE 검증, 동일 접수 재호출 방지, `CS_LIVE_POST_APPROVED` 스위치
- `claude_agent/graph.py` LangGraph, `llm.py` 공급자, `knowledge.py` 로더·검색, `store.py` 케이스 저장, `output.py` SimpleText, `service.py` 진입점
- `knowledge/playbook.md` 응대 플레이북(데이터), `knowledge/updates/` 드롭인, `knowledge/updates/promotion-master.md` 프로모션 원장 전사
- `main.py`: `CS_AGENT_ENABLED=true` + `CS_AGENT_IMPL=claude`일 때만 새 Agent. 기본값은 기존 동작 그대로

## 5. 실행
```powershell
$env:CS_AGENT_ENABLED='true'; $env:CS_AGENT_IMPL='claude'
$env:ANTHROPIC_API_KEY='<키>'; $env:AITOP100_ACTION_TOKEN='<토큰>'   # 채팅에 붙여넣지 말 것
$env:CS_LIVE_POST_APPROVED='false'   # 실접수는 승인 후 true
$env:LIVE_TEST_ENABLED='true'; python tools/run_public_tc_live.py L-03 L-11 --turns 6
```
라이브 러너는 실제 모델이 고객 역할도 맡아 TC 상황대로 대화하고 `.state/live_tc_report.json`에 말풍선별 지연·글자 수·도구 호출을 기록한다. POST는 스위치가 꺼져 있으면 네트워크로 나가지 않는다.

## 6. 남은 위험
**Critical**
- 실제 모델 Tool Calling 미검증. 프롬프트·플레이북은 15 TC 기준으로 작성했지만 모델이 정확한 순서를 고르는지는 라이브 실행 전까지 미지수.
- 평가 대화에서 case metadata(인입 계정)가 실제로 어떤 형식으로 오는지 미확인. 형식이 다르면 회원 특정이 안 되고 개인 조회·접수가 모두 막힌다(안전하게 실패). 첫 라이브 실행에서 반드시 확인.
- 실접수 스위치를 켜면 고객 의사 확인은 모델 판단에 의존한다(서버는 대상·금액·코드만 강제).

**High**
- 판매자 사업자정보 공시 값(Y-24)이 지식에 없음 → 값 대신 「사업자정보」 페이지 안내. Gemini가 공시 값을 수집하면 `knowledge/updates/`에 추가.
- 현금영수증 발행 기준(대상·기한)은 TC 상황 문장 기반으로 플레이북에 넣었고 원문 규정 파일은 미확보.
- 영업일 계산은 주말만 제외(공휴일 달력 미확보).
- 지연: 모델 1~3회 왕복 + Action API 왕복. Opus 5.5 low effort 기준 p95 미측정. 지연이 크면 `CS_LLM_MODEL=claude-sonnet-5-5` 또는 `claude-haiku-5-5`로 전환해 라이브 러너로 비교.
- case metadata 위조 가능성: 첫 메시지에 metadata를 넣으면 그 계정으로 바인딩된다. 평가 채널 전제의 설계이며 실서비스라면 채널 인증 연동이 필요.
- SQLite 단일 인스턴스 전제(다중 worker 시 케이스 상태 공유 불가). 개인정보는 정제 후 저장하지만 디스크 접근 통제 필요.

**Medium**
- 지식 검색은 문자 bigram BM25(임베딩 없음). 관련 지식 후보 품질은 질문 표현에 따라 흔들림.
- 음성 전사는 OpenAI 키가 있을 때만. 없으면 텍스트 재질문.

---

# 2차: 실전 연결 검증 준비 및 배포 전 Critical 점검 (2026-10-31)

## 실제 호출 결과
| 항목 | 결과 |
|---|---|
| 자격증명 | `ANTHROPIC_API_KEY`·`AITOP100_ACTION_TOKEN` 모두 **미설정**(프로세스·사용자 환경변수·`.env.local` 확인, 값 미출력) |
| 실제 Anthropic 호출 / Tool Calling | **0회 — 미검증** (`tools/live_probe.py` → BLOCKED, exit 2) |
| 실제 Action API GET | **0회 — 미검증** |
| 실제 TC LLM 판단·호출 순서 | **0/15 — 미검증** (`tools/run_public_tc_live.py` → BLOCKED) |
| p50/p95, 토큰, 비용 | 측정 불가(실호출 없음). 측정 코드는 준비됨 |
| POST / reset / 배포 / push / 제출 | 0 / 0 / 0 / 0 / 0 |
| 테스트 | 327 passed (Mock·로컬, 외부 호출 0) |

## 인증 Critical 점검 결과
- **인입 계정의 출처**: 웹훅 payload `d`에서 코드가 받는 필드는 `content, botUserKey, botGroupKey, callbackToken, id`뿐이다. 「인입 계정: 회원 로그인 · 이름 · 019-****-NNNN」은 공개 TC 문서의 `case metadata` 본문에만 있고, 평가 때 이것이 메시지 **본문 텍스트**로 오는지 별도 필드로 오는지는 확인되지 않았다. 카카오 봇 공식 문서(developers.kakao.com/docs/ko/bot/rest-api, /common)는 이번 조회에서도 404로 열리지 않았다.
- **누가 인증했는가**: 본문 텍스트는 대화 상대가 입력할 수 있으므로 인증값이 아니다. → 기본값을 **미신뢰**로 변경했다.
- 현재 단계 분리:
  1. 계정 인증 — 신뢰 출처만 인정: (a) 운영자가 확인한 구조화 필드 `CS_TRUSTED_ACCOUNT_FIELD`, (b) 신뢰 하네스의 `trusted_account`(공식 TC 파일), (c) 운영자가 평가 채널 주입을 확인한 뒤 켜는 `CS_TRUST_CASE_METADATA=true`(케이스 첫 메시지에서만). 기본은 모두 꺼져 있다.
  2. 회원 연결 — 이름 + 전화 앞3·끝4 + ACTIVE + 유일 일치. **식별일 뿐 인증이 아니며** 1단계가 신뢰일 때만 실행한다. 형식이 불명확하면(`ACCOUNT_FORMAT_UNCLEAR`) API-13도 호출하지 않는다.
  3. 주문 귀속 — 주문마다 API-07로 별도 확인.
- 미신뢰 상태에서는 API-13을 포함한 모든 민감 GET과 POST가 네트워크 호출 전에 차단된다(`ACCOUNT_NOT_TRUSTED`). 공개 GET(상품·프로모션·재고)과 담당자 이관(API-35)만 가능하다.
- 웹훅마다 payload **키 이름만** 로그로 남겨(값 제외) 평가 채널이 어떤 필드를 보내는지 첫 실연결에서 확인할 수 있게 했다.

## POST 서버 검증 (CS_LIVE_POST_APPROVED=false 유지)
모델이 원한다는 이유만으로는 실행되지 않는다. 순서대로 모두 통과해야 하며, 마지막 스위치가 꺼져 있으면 네트워크로 나가지 않는다.
1. 허용 작업: 봇 재량 작업 8종(API-24/25/27/28/29/32/33/35)만. 나머지 POST는 `HUMAN_ONLY_OPERATION`, 모델 도구 목록에서도 제외
2. 본인 귀속: 주문·배송·결제를 이 케이스에서 확인했어야 함
3. 금액·권한 상한: 환불 ≤ 결제액 및 ≤ 50,000원(에스컬레이션 절차서 제5조②, `CS_BOT_REFUND_CAP`), 보상 쿠폰 ≤ CARE10000, 케이스당 쿠폰 1장, 긴급 출고 수량 ≤ 주문 수량, 상세주소(숫자 포함 8자 이상)
4. 공식 정책: `policy_refs`의 규정 id가 지식 베이스에 실제로 있어야 함
5. 고객 의사: 고객 본인 메시지에 해당 작업 요청(키워드 + 요청형, 의문문 제외, 이후 거절 없음) 또는 서버가 기록한 정확히 같은 제안에 대한 다음 턴 동의. 없으면 `CUSTOMER_CONFIRMATION_REQUIRED`로 제안만 저장
6. 중복 방지: 같은 작업+대상은 케이스당 1회. 본문이 달라도 재전송하지 않음
7. 실접수 스위치

남은 한계: 5번은 규칙 기반이라 우회 표현을 모두 막지 못한다. 3번의 50,000원은 권한 위임표 원문이 아니라 절차서 인용 조항 근거다.

## 배포 가능 여부: **불가 (현시점)**
- 실제 LLM·Action API·카카오 왕복 검증 0회
- 인입 계정 전달 형식 미확인 → 현재 설정으로 배포하면 개인 조회·접수가 전부 차단된다(안전하지만 TC 대부분 실패)
- 실연결 검증 후 다음 중 하나가 필요: 구조화 필드 확인(`CS_TRUSTED_ACCOUNT_FIELD`) 또는 평가 채널이 metadata를 주입한다는 확인 후 `CS_TRUST_CASE_METADATA=true`(위조 위험 수용 결정)

## 실행 방법
1. `2026-AI-TOP100-claude\.env.local.example`을 같은 폴더의 `.env.local`로 복사해 키·토큰 입력(git 제외됨)
2. `python tools/live_probe.py` — LLM 1회 + 공개 GET 2회
3. `python tools/run_public_tc_live.py` — 대표 5개(L-47, L-23, L-03, L-11, L-20). `all`이면 15개
4. 결과: `.state/live_tc_report.json` (말풍선별 지연·LLM 횟수·토큰·비용·도구 호출·오류, p50/p95)
