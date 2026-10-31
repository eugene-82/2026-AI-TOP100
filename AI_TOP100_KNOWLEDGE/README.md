# AI TOP 100 통합 지식 베이스

교동마을 산지직송 CS Agent가 대회 공개 자료를 출처와 함께 찾아보도록 만든 오프라인 스냅샷이다. 미션은 고객 문의에 정책과 Action API를 적용하되 고객 인증, 대상 확인, 승인과 실제 처리 결과를 구분하는 것이다. 이 폴더의 자료는 실제 접수 권한이 아니다.

## 폴더 구조

- `00_SOURCE/`: 기존 저장소에서 복사한 공식 원본·추출물·인터뷰·공개 TC·API 명세·코드·검증 기록. `tests`와 Mock 코드는 참고용으로 분리한다.
- `01_OFFICIAL/`: 원본별 출처·해시·추출 상태와 조항 수.
- `02_POLICIES/`: 정책·사실 정규화 레코드 및 기존 검토 목록.
- `03_INTERVIEWS/`: 관계자 8명(이민준·고길동·구방만·박수복·홍이장·김청년·박민아·홍보라)과 출처별 발언 원문·요지·미확보 항목.
- `04_ACTION_API/`: OpenAPI 원문으로부터 정리한 41개 operation과 50개 schema.
- `05_PUBLIC_TC/`: 공개 TC 15개, 원문·편집 안내·실검증 상태 분리.
- `06_SEARCH/`: 273개 검색 레코드, 색인과 읽기 전용 검색 도구.
- `08_VALIDATION/`: 출처·해시·참조·검색·테스트 검증 결과.
- `MISSING_INFORMATION.md`, `MASTER_INDEX.json`: 미확보 정보와 전체 파일 목록.

## 공식 원본과 현황

원본 파일은 13개 컨테이너다. 기존 8개에 더해 홍이장 인터뷰(`gaetmaeul-fishing-log.xlsx`, `consignment-contract.pdf`), 구방만 인터뷰(`siwon-delivery-log.zip`, `handover-absence-log.zip`), 김청년 인터뷰(`youth-event-ops.zip`)를 통해 총 5종 컨테이너(12개 원본·추출 파일)를 신규 수집·보존했다. 각 URL, 해시, 조항 수와 추출 상태는 `01_OFFICIAL/original_manifest.json`에 있다.

원본과 연결된 공식 정책 **183개**(기존 145 + 위탁계약서 18 + 조업기록 규칙 6 + 시원배송 규칙 7 + 인계대장 규칙 1 + 체험운영기준 6), 사실·안내를 포함한 정책/사실 레코드 **209개**(기존 161 + 신규 48), 통합 검색 레코드 **273개**다. 제3자 보호 일부와 위임표는 부분 요약·발췌로 표시했으며 정책의 적용 가능성은 별도 판단 사항이다.

이민준·고길동·홍이장·박수복·김청년·구방만 6명의 인터뷰 원문과 홍보라(`https://pf.kakao.com/_KfIxaX`)를 포함한 7명의 카카오 채널이 보존되었다. 박민아는 출하장 업무 인계 대장으로 갯마을 냉동 집하 배정 기사(`TR-GM-02`) 역할이 확인되었다. 정확한 범위와 미확보 자료는 `03_INTERVIEWS/people.json` 및 `MISSING_INFORMATION.md`에 있다.

## 검색과 Agent 연결

```powershell
.venv\Scripts\python.exe AI_TOP100_KNOWLEDGE\06_SEARCH\search.py "배송 계약 집하" --limit 10
```

명령은 상위 저장소를 현재 디렉터리로 실행한다. `documents.jsonl`의 각 기록은 `source`, `source_hash`, `article`, 출처 유형과 신뢰도를 가진다. 공개 TC와 인터뷰는 각각 fixture와 사용자 제공 발언으로 표시되며 실제 고객 사실이나 공식 승인으로 취급하지 않는다. 기존 Agent의 `cs_agent/official_knowledge.py`는 기존 `knowledge/official/`의 별도 형식을 읽으므로 이 폴더를 그대로 경로 교체할 수 없다. 런타임 코드는 변경하지 않았으며 향후 읽기 전용 어댑터와 접근통제, 검색 품질 평가를 거쳐야 한다.

## 검증과 배포

전체 pytest **282개 통과**. 원본 해시, 220개 검색 레코드의 출처, 41개 API 및 schema 참조, TC 15개, 검색 샘플 4건을 검사했다. 세부 결과는 `08_VALIDATION/`에 있다. 검색 2개에서 기대 문서가 상위 10개 안이나 상위 3개 밖이므로 검색 품질은 개선 여지가 있다.

실제 OpenAI 호출, Claude fallback, Action API GET, Railway Agent 배포와 카카오톡 왕복은 독립 검증되지 않았다. 실제 인증 연동 및 승인 검증도 부재다. 다음 우선순위는 신뢰된 인증·상태 연동 설계, 사용자가 설정한 환경변수로 OpenAI 및 공개 TC GET 검증, 격리된 카카오 왕복 준비다. 운영 배포 및 실제 변경·접수는 별도 사용자 승인 전 금지다.
