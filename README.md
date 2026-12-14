# 2026-AI-TOP100

2026 AI TOP100 예선용 카카오톡 봇 웹훅 서버입니다. FastAPI가 카카오에서 메시지 이벤트를 받으면 HTTP `204`로 먼저 응답하고, 백그라운드에서 만든 답변을 카카오 콜백 API로 보냅니다.

현재 답변 함수는 입력이 `안녕`이면 `echo: 안녕`을 반환합니다. 모델이나 서비스 연동은 [`main.py`의 `generate_reply()`](main.py)에서 시작할 수 있습니다.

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

## 로컬 실행

Python 3.9 이상이 필요합니다. Windows PowerShell에서 아래 명령으로 실행할 수 있습니다.

```powershell
git clone https://github.com/eugene-82/2026-AI-TOP100.git
cd 2026-AI-TOP100
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

다른 터미널에서 상태를 확인합니다.

```powershell
curl.exe -i http://localhost:8000/
```

`200 OK`와 `{"ok":true}`가 반환됩니다. 상태 확인에는 카카오 봇 토큰이 필요하지 않습니다.

## 환경 변수

| 이름 | 언제 필요한가요? |
| --- | --- |
| `BOT_TOKEN` | 실제 답변을 보내기 위한 카카오 봇 토큰입니다. 서버 환경 변수로 주입합니다. |
| `WEBHOOK_HEADER_NAME` | 웹훅 등록 시 사용자 지정 헤더를 설정한 경우, 해당 헤더 이름을 입력합니다. |
| `WEBHOOK_HEADER_VALUE` | 헤더 이름을 설정한 경우 카카오에 등록한 헤더 값을 함께 입력합니다. |
| `PORT` | 서버가 수신할 포트입니다. `python main.py`로 실행하면 기본값은 `8000`입니다. |

## 카카오 연동

1. 서버를 배포하고 환경 변수에 `BOT_TOKEN`을 추가합니다. 이 저장소의 [`Procfile`](Procfile)은 배포 환경에서 전달한 `PORT`로 Uvicorn을 시작합니다.
2. 카카오 봇 설정에 공개 HTTPS 주소의 `/webhook`을 등록합니다. 사용자 지정 헤더를 사용한다면 서버에도 같은 이름과 값을 설정합니다.
3. 카카오에서 테스트 메시지를 보내고 답변을 확인합니다. 서버 로그의 `callback ok`는 콜백 성공을 뜻하며, `callback failed` 또는 `callback request error`는 콜백 전송 실패를 뜻합니다.

## 엔드포인트

| 요청 | 동작 |
| --- | --- |
| `GET /` | 서버 상태를 `200 OK`와 `{"ok":true}`로 반환합니다. |
| `POST /webhook` | `op=0`, `t=MESSAGE_CREATE`이고 `d.callbackToken`이 있는 이벤트를 백그라운드 작업으로 예약합니다. 수신 응답은 `204 No Content`입니다. |
| `POST /webhook`에서 설정된 검증 헤더가 불일치 | `401 Unauthorized`를 반환합니다. |

## 답변 로직 수정

[`generate_reply(text, d)`](main.py)에 비동기 답변 생성 로직을 넣고 문자열을 반환합니다. `text`에는 메시지 내용이 들어가며, `d`에는 카카오 이벤트 데이터가 들어갑니다.

답변 생성 제한 시간은 240초입니다. 시간 초과나 처리 오류가 발생하면 안내 문구를 콜백으로 보냅니다. 긴 응답은 최대 1,000자씩 말풍선 3개로 나뉘며, 3,000자를 넘는 부분은 잘립니다. 이벤트 ID의 중복 기록과 백그라운드 작업은 서버 프로세스의 메모리에 보관됩니다. 콜백 전송 실패는 서버 로그에 기록됩니다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| [`main.py`](main.py) | FastAPI 엔드포인트, 이벤트 처리, 답변 생성, 콜백 전송 |
| [`requirements.txt`](requirements.txt) | FastAPI, Uvicorn, HTTPX 의존성 |
| [`Procfile`](Procfile) | 배포 환경의 서버 시작 명령 |
