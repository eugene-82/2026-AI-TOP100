"""Server-side check that the customer asked for an action, independent of the model.

An action is allowed only when a customer message in this case explicitly requests that
kind of action (keyword + request form, not a question), or when the customer agreed to
the exact proposal the server recorded on an earlier turn.
"""

import re

OP_KEYWORDS = {
    "API-24": r"주소|배송지",
    "API-25": r"일정|내일|익일|모레|출고일|날짜",
    "API-27": r"독촉|빨리|급해|긴급|서둘",
    "API-28": r"재배송|다시\s*보내|재출고|다음\s*(배|편|운송)|보내\s*(주|줘)|교환",
    "API-29": r"환불|돈\s*돌려|취소하고",
    "API-32": r"현금\s*영수증",
    "API-33": r"쿠폰|차액|보상|돌려",
}
REQUEST = r"(해\s*주세요|해주세요|해\s*줘|주세요|줘요|부탁|원해요|원합니다|할게요|할래요|로\s*해|으로\s*해|바꿔|변경해|발행해|보내\s*주|돌려\s*주)"
QUESTION = r"(나요|까요|가요|인가요|되요\?|돼요\?|될까|되나|가능한가|가능해요\?|\?)\s*$"
NEGATIVE = r"(아니요|아뇨|아니에요|싫어|취소할게|잠깐|말고|안\s*할게|하지\s*마|보류)"
AFFIRM = r"^(네|예|응|넵|맞아요|맞습니다|좋아요|좋습니다|그렇게|진행|그걸로|부탁|해\s*주세요|해주세요|ok|오케이)"


def is_request_for(op, text):
    """The topic may sit in one sentence and the request in the next ("주소 잘못 넣었어요.
    성남시로 바꿔주세요."), so the keyword is matched per message and the request form per
    sentence; a request phrased as a question does not count."""
    if op not in OP_KEYWORDS or not text or not re.search(OP_KEYWORDS[op], text):
        return False
    sentences = [s.strip() for s in re.split(r"[.!\n]|(?<=요)\s", text) if s.strip()]
    return any(re.search(REQUEST, s) and not re.search(QUESTION, s) for s in sentences)


def is_negative(text):
    return bool(re.search(NEGATIVE, text or ""))


def is_affirmative(text):
    t = (text or "").strip().lower()
    return bool(re.search(AFFIRM, t)) and not is_negative(t)


def customer_requested(op, customer_messages):
    """customer_messages: oldest -> newest, current message last."""
    for i in range(len(customer_messages) - 1, -1, -1):
        msg = customer_messages[i]
        if is_request_for(op, msg):
            # A later refusal withdraws an earlier request.
            return not any(is_negative(m) for m in customer_messages[i + 1 :])
    return False
