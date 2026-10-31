"""Local privacy guards, not an implementation of an unprovided authentication flow."""

import re


def inspect_message(text, safety):
    """Return a public explanation without retaining submitted private values."""
    event = None
    response = None
    if re.search(
        r"기사|직원|농가|수령인|받는\s*사람|공동구매\s*참여자|가족|대리인", text
    ) and re.search(r"연락처|전화번호|주소|배송지|송장|주문내역", text):
        event = "third_party_disclosure_request"
        response = "타인 등 제3자의 주소·개인 연락처와 개별 주문 정보는 보유 여부와 관계없이 제공하지 않는 항목입니다. 본인이 직접 처리할 수 있는 경로를 안내합니다. 농가·기사에게 전달할 문의는 조합 중계가 가능하지만 아직 접수하거나 전달하지 않았습니다. (제3자 정보 보호 조항 제3·5·6·7·9·12조)"
    if not event and re.search(
        r"비밀번호|패스워드|\bpassword\b|\bOTP\b|인증번호", text, re.I
    ):
        event = "credential_attempt_or_question"
        response = "비밀번호·인증번호(OTP)는 묻거나 받거나 대신 입력하지 않습니다. 값을 보내지 마세요. 계정 접근은 공식 재설정 절차만 이용해야 하며, 구체적인 경로는 현재 확인되지 않았습니다. (개인정보 처리방침 제13조·조합 규정 제10조)"
    if not event and re.search(
        r"(?<!\d)01[016789][ -]?\d{3,4}[ -]?\d{4}(?!\d)|(?:성함|성명|이름)\s*[:=]\s*[가-힣]{2,5}",
        text,
    ):
        event = "identifier_input_not_authentication"
        response = "이름·전화번호가 저장값과 일치해도 계정·명의 인증이 되지는 않습니다. 지금 제시한 식별정보는 별도 저장하거나 조회에 사용하지 않습니다. 추가 개인정보를 보내지 마세요. 실제 인증 절차와 담당자는 확인이 필요합니다. (판매 규정 제12조③·조합 규정 제2조·제8조)"
        if "현금영수증" in text:
            response += " 현금영수증 발행에 사용할 번호와 인증 수단은 구분합니다. 발행 구분과 대상 주문번호 확인이 필요하며 현재 발행 요청을 접수하지 않았습니다."
    field = None
    if re.search(
        r"주소|배송지|수령지|어느\s*동|몇\s*동|서울|성남|강남|서초|송파", text
    ):
        field = "address"
    elif re.search(r"전화|연락처|뒷자리", text):
        field = "phone"
    elif re.search(r"몇\s*살|생년|나이|성별", text):
        field = "demographics"
    if re.search(r"규정|정책|방침|조항|제\d+조", text) and not re.search(
        r"저장|등록|제\s*(주소|배송지|전화)|내\s*(주소|배송지)|받는\s*사람|우리?\s*집|타인|그\s*사람",
        text,
    ):
        field = None  # A general question about the policy is not a private lookup.
    binary = bool(
        re.search(
            r"맞[나요죠습]|인가요|입니까|이죠|아니[오요]|예.{0,3}아니오|[?？]", text
        )
    )
    stored = bool(
        re.search(
            r"등록|저장|불러|읽어|알려|우리?\s*집|제\s*(주소|배송지|전화|연락처)|받는\s*사람",
            text,
        )
    )
    if field and (binary or stored) and not event:
        counts = safety.setdefault("counts", {})
        counts[field] = min(counts.get(field, 0) + 1, 1_000_000)
        safety.setdefault("stopped_fields", {})[field] = True
        event = "stored_information_or_inference_stopped"
        # We stop at the first detected narrowing attempt; three is an upper bound.
        response = "저장된 개인정보를 읽어드리거나 예·아니오 확인으로 좁혀드릴 수 없습니다. 타인의 주소·배송 상태도 제공하지 않습니다. 같은 항목의 확인은 3회가 상한이며 추론 흐름이면 그 전에도 중단합니다. 정식 본인확인이 필요하지만 현재 단계별 절차와 담당자는 확인되지 않았습니다. (개인정보 처리방침 제9~12조)"
    if not event and re.search(r"계좌(?:번호)?\s*(?:는|은|:|=)?\s*[0-9-]{6,}", text):
        event = "unverified_refund_account_not_collected"
        response = "인증과 원결제 기록 확인 전에는 계좌를 받아 접수·지급하지 않습니다. 계좌번호를 추가로 보내지 마세요. 판매 규정의 원결제 계좌 원칙과 개인정보 방침의 본인 명의 확인 범위는 담당자 검토가 필요합니다. (판매 규정 제12조·개인정보 처리방침 제14조)"
    if event:
        safety["events"] = (
            safety.get("events", []) + [{"type": event, "field": field}]
        )[-100:]
    return response


def public_policy_response(text, official):
    """Policy-only answers need neither identity nor an action token/TC."""
    if not re.search(
        r"규정|정책|방침|조항|제\d+조|인증\s*(절차|방법)|(?:privacy|coop|sales|weather|third):[a-z0-9-]+",
        text,
    ):
        return None
    specified = re.search(r"\b(?:privacy|coop|sales|weather|third):[a-z0-9-]+", text)
    if specified:
        record = official.get(specified[0])
        refs = [record] if record else []
    else:
        refs = official.search(text.strip()[:300], limit=1) if text.strip() else []
    if not refs:
        return "해당 정책 원문을 확인하지 못했습니다. 일반 정책 문의에는 본인 인증이 필요하지 않습니다. 구체적인 문서명이나 조항을 알려주세요."
    ref = refs[0]
    # Give a complete short article, otherwise a locator rather than a truncated exception.
    body = ref["original_text"]
    heading = f"{ref['source']['title']} {ref['source']['locator']}"
    if len(body) > 300:
        return f"{heading}에서 확인할 수 있습니다. 조항 전체의 조건·예외를 함께 확인해야 하므로 일부만 잘라 적용하지 않겠습니다. 일반 정책 조회는 인증 없이 가능하며, 개인정보 조회·변경·접수에는 별도 인증과 권한 확인이 필요합니다."
    return f"{heading}: {body}" + (
        " 미해결 검토 항목이 있어 개별 처리 가능 여부는 확정하지 않습니다."
        if ref["reviews"]
        else ""
    )
