# 지식 업데이트 드롭인 폴더 (Gemini 수집 → Agent 반영)

Agent 코드는 이 폴더와 `AI_TOP100_KNOWLEDGE/`를 실행 중에 읽기만 한다. 파일을 추가·수정하면 최대 10초 안에 재배포 없이 반영된다(mtime 감시). 깨진 파일은 건너뛰고 나머지 지식은 계속 쓴다.

## 형식
- `*.md`: 맨 위 선택적 front matter(`source`, `kind`), 본문은 `## 제목` 단위로 잘라 한 문서씩 색인한다.
- `*.json`: `[{"id": "...", "kind": "policy|fact|interview|update", "title": "...", "text": "...", "source": "..."}]` 또는 `{"records": [...]}`.
- `AI_TOP100_KNOWLEDGE/02_POLICIES/policies.json`, `03_INTERVIEWS/people.json`은 기존 스키마 그대로 재생성하면 된다.
- 응대 순서·핵심 수치를 바꾸려면 `knowledge/playbook.md`를 고친다(시스템 프롬프트에 그대로 들어감).

## 규칙
- 원문을 그대로 넣고 출처를 적는다. 추정은 `kind: speculation`으로 구분한다.
- 실제 토큰·고객 개인정보는 넣지 않는다.
- 추가 후 `python -m pytest tests/test_claude_agent.py -q`로 로더 회귀를 확인한다.
