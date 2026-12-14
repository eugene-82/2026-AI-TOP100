# 2026-AI-TOP100

## 카카오 메시지 처리 구조

[FastAPI 웹훅](main.py)은 메시지 처리가 끝나기 전에 HTTP 204로 수신을 알립니다. 사용자에게 보낼 답변은 별도 콜백으로 전달합니다.

```mermaid
sequenceDiagram
    participant K as 카카오
    participant W as FastAPI 웹훅
    participant H as 비동기 메시지 처리
    participant C as 카카오 콜백 API
    K->>W: POST /webhook
    alt 설정된 검증 헤더 불일치
        W-->>K: 401 Unauthorized
    else 잘못된 JSON, 처리 대상 외 이벤트 또는 중복 ID
        W-->>K: 204 No Content
    else 새 메시지와 callbackToken
        W->>H: asyncio.create_task로 작업 예약
        W-->>K: 204 No Content
        H->>H: generate_reply 실행
        opt 시간 초과 또는 생성 오류
            H->>H: 안내 문구로 대체
        end
        H->>C: POST /v1/bot/callback · 토큰과 simpleText
    end
```

`OP_DISPATCH`의 `MESSAGE_CREATE` 이벤트에 `callbackToken`이 있어야 작업을 예약합니다. 이벤트 ID가 있으면 프로세스 메모리에 기록해 중복 처리를 줄입니다. 현재 `generate_reply`는 입력 앞에 `echo: `를 붙여 반환합니다.
