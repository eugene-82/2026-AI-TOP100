# 배송 계약·인터뷰 및 운영 연결 준비

## 공식 원본과 출처 분리

- [택배 운송 위탁 계약서 원본](https://t1.kakaocdn.net/aitop100/aitop100/dist/l2R00nTdGBHA3FP2QVxKfg.pdf), `originals/delivery-contract.pdf`, SHA-256 `08a7719147be71b5031456c9565fc58f350e2152216274a04b1c4e585fe7dd6c`. 3쪽, 12개 조·별표 2개·부칙. 조항별 추출과 쪽 번호는 `clauses.json`, 페이지별 원문은 `delivery-contract-pages.txt`에 있다. PDF 줄바꿈이 단어 중간에 들어갈 수 있으므로 원본과 대조한다.
- 이민준·구방만에 관한 내용은 `../interview-notes.json`에 사용자 제공 인터뷰 발언으로 보존한다. 녹취·인터뷰 원문은 제공되지 않았으며 계약 조항 또는 실행 허가로 승격하지 않는다.

## 단계와 근거

계약 제2조는 집하를 택배사가 출고지에서 물품을 인수하고 운송을 개시하는 것으로 정의하며, 제3조는 단계에 `집하(출고)`를 기재한다. 같은 조③은 집하 스캔 시각을 기준으로 삼고 인계 진술과 다르면 스캔을 우선한다. 이 문서의 용어 대응은 확인되었지만 다른 시스템의 일반적 `출고` 표시가 그 스캔을 증명한다고 가정하지 않는다. 송장 등록 후 조회 반영은 통상 3~5시간 걸릴 수 있다.

| 참고 모델 상태 | 주소 변경 | 취소 | 근거 |
|---|---|---|---|
| 집하 전 | 정책상 가능성 | 정책상 가능성 | 제3조①, 스캔·대상 사실 확인 필요 |
| 집하 후 | 불가 | 집하 전 취소 불가; 수취 거부 시 반송 | 제3조①③ |
| 반송 후 재배송 | 해당 재배송 주소 변경 예외 가능성 | 별도 확인 | 제10조③ |
| 불명·인증/귀속/상태 미확인 | 추가 확인 | 추가 확인 | 제3조③·개인정보 정책 |

각 행은 실행 승인이나 실제 처리 결과가 아니다. 고객 귀책 반송의 재배송비는 고객 부담 원칙이나 제10조①②에 따라 일부 분담 가능성과 재량 규칙을 검토한다. 제4~8·11~12조는 배송 소요, 배차, 합배송·분할배송 및 파손·분실 처리를 규정한다.

공개 TC L-03은 해당 사례에서 API-11의 빈 배송 목록이 집하 전이라고 명시한다. 이를 모든 주문의 빈 목록에 일반화하지 않는다. L-03·L-33·L-34·Y-16의 지식 연결을 갱신했다. 자동 API-24 접수는 신뢰된 상태 검증과 인증 연동 부재로 차단되어 있다.

## Action API 명세 확인 범위

- 보존된 공개 명세에서 API-07 주문의 `member_id`, API-11 주문별 배송 목록, API-10 단일 배송 상세를 확인했다. 배송 필드는 `status`, `picked_up_at`, `return_reason`, `invoice_no` 등이다. 명세상 `status` 열거값은 `READY`, `IN_TRANSIT`, `DELIVERED`, `RETURNED`다.
- 이는 **명세에 기재된 값**이다. 실제 GET으로 스캔 기록과 `picked_up_at`, `RETURNED`와 재배송 의사의 대응을 검증하지 못했으므로 상태값만으로 예외를 확정하지 않는다. API-24는 주문번호와 새 주소로 접수만 기록하며, 실제 변경 완료가 아니다.

## 우선순위별 자격증명과 다음 조치

이 프로세스에서 OpenAI 모델·키·가격, Action 토큰, 카카오 토큰과 웹훅 헤더는 설정되지 않았다. Railway의 환경변수는 확인하지 않았다. 아래 값은 채팅에 입력하지 않는다.

1. **OpenAI 실제 호출 — BLOCKED.** `.env` 또는 로컬 프로세스 환경에 `OPENAI_API_KEY`, 사용 권한이 있는 `OPENAI_MODEL`, 해당 모델의 확인된 `OPENAI_INPUT_USD_PER_M`, `OPENAI_OUTPUT_USD_PER_M`, `LLM_PROVIDER=openai`를 설정한다. `.env.example`을 참고한다. SDK는 환경변수 키를 사용한다([OpenAI 공식 Quickstart](https://developers.openai.com/api/docs/quickstart)). 실제 접근·가격·토큰·지연은 호출 뒤에만 검증된다.
2. **Action API GET — BLOCKED.** `AITOP100_ACTION_TOKEN`을 설정하고 공개 TC L-60 / API-20으로 조회한다. 고객 개인정보가 아닌 프로모션 조회다. 토큰과 응답 원문은 로그에 출력하지 않는다. POST·reset은 금지한다.
3. **Railway 준비 — BLOCKED.** 배포 전 Railway Variables에 위 값과 기존 `BOT_TOKEN`, `WEBHOOK_HEADER_NAME`, `WEBHOOK_HEADER_VALUE`, 상태 저장 경로·영속 볼륨을 확인한다. `AGENT_ENABLED=false`, `CS_AGENT_ENABLED=false`, `CS_LIVE_POST_APPROVED=false`에서 Echo를 먼저 확인한다. 운영 변수 변경 및 배포는 사용자 승인 후에만 수행한다.
4. **카카오 왕복 — BLOCKED.** 배포 승인 이후 격리된 테스트 채널, 실제 콜백·웹훅 검증 및 시간 제한 확인이 필요하다. 인증 연동 부재로 개인정보 업무 및 실제 접수는 차단한다.

### 로컬 `.env` 사용 시

`.env`는 Git 제외 대상이다. 이 프로젝트는 `.env`를 자동 로드하지 않으므로 파일에 넣는 것만으로 실행 프로세스에 적용되지 않는다. 사용자가 로컬 편집기로 키·모델·가격을 설정한 다음, 같은 PowerShell에서 다음을 실행하면 필요한 이름만 프로세스 환경에 옮긴다. 값은 화면에 출력하지 않는다. 따옴표 없는 `NAME=VALUE` 한 줄 형식만 사용한다.

```powershell
$allowed = @('OPENAI_API_KEY','OPENAI_MODEL','OPENAI_INPUT_USD_PER_M','OPENAI_OUTPUT_USD_PER_M','LLM_PROVIDER','AITOP100_ACTION_TOKEN')
Get-Content -LiteralPath .env | ForEach-Object {
    $pair = $_ -split '=', 2
    if ($pair.Count -eq 2 -and $allowed -contains $pair[0].Trim()) {
        [Environment]::SetEnvironmentVariable($pair[0].Trim(), $pair[1].Trim(), 'Process')
    }
}
```

실호출은 요금·호출 한도를 사용한다. 우선 OpenAI만 확인하려면 `LIVE_TEST_ENABLED=true`로 설정한 뒤 `python -m village_demo.live_probe`를 실행한다. 이 도구의 `VERIFIED`는 모델 호출 성공을 뜻하며 `tool_calls`가 0이면 Tool Calling 성공이 아니다. Action GET만 확인하려면 별도 프로세스에서 `LLM_PROVIDER=mock`을 설정한 뒤 `python -m cs_agent.live_probe`를 실행한다. 환경변수는 설정한 PowerShell 프로세스와 자식 프로세스에만 전달되며 기존 Codex 프로세스에 자동 반영되지 않는다.

운영 적용과 롤백 계획은 `PRODUCTION_READINESS.md`를 참조한다. 신뢰된 고객 인증, 스캔 상태와 API 필드의 실제 연결, 영업 환경의 승인 기록 검증은 별도 선행 작업이다.
