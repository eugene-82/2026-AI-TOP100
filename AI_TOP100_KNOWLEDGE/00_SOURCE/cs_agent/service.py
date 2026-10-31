import asyncio
import os
import re
import time
from pathlib import Path

from village_demo.agent import Budget
from village_demo.llm import configured_llm

from .agent import CSAgent
from .client import PUBLIC_TCS, ActionClient, ActionError, CallLimiter
from .policy import KnowledgeStore, PolicyGate
from .privacy import inspect_message, public_policy_response
from .state import Sessions, simple_text

ROOT = Path(__file__).resolve().parents[1]
_locks = {}


def explicit_tc(text):
    matches = re.findall(
        r"(?<![A-Za-z0-9-])(?:L-\d{2}|[RY]-\d{2}(?:-[a-z])?)(?![A-Za-z0-9-])", text
    )
    if len(set(matches)) > 1:
        raise ActionError("AMBIGUOUS_TC")
    if matches and matches[0] not in PUBLIC_TCS:
        raise ActionError("PUBLIC_TC_REQUIRED")
    return matches[0] if matches else None


async def _reply(text, data):
    user = str(data.get("botUserKey", "")) + "|" + str(data.get("botGroupKey", ""))
    if not data.get("botUserKey"):
        return "상담 고객 식별자가 없습니다. 본인 대화 채널에서 다시 요청해 주세요."
    state_dir = Path(os.getenv("CS_STATE_DIR", str(ROOT / ".state")))
    state_dir.mkdir(parents=True, exist_ok=True)
    sessions = Sessions(state_dir / "sessions.sqlite3")
    if len(_locks) > 1000 and user not in _locks:
        return "상담량이 많습니다. 잠시 후 다시 시도해 주세요."
    lock = _locks.setdefault(user, asyncio.Lock())
    async with lock:
        client = None
        llm = None
        state = None
        try:
            tc = explicit_tc(text)
            state = sessions.load(user, tc)
            if state:
                # No trusted account binding exists; claims in inbound data are ignored.
                state.update(
                    auth_status="UNVERIFIED",
                    member_id=None,
                    target_verified=False,
                    pending=None,
                    confirmed_digest=None,
                    evidence={},
                )
            safety = sessions.load_privacy(user)
            blocked = inspect_message(text, safety)
            if blocked:
                sessions.save_privacy(user, safety)
                # Never store credential/account values or private guesses in history.
                if state and state["bubble_count"] < 10:
                    state["bubble_count"] += 1
                    state["history"] = (
                        state["history"]
                        + [
                            {
                                "role": "user",
                                "text": "[개인정보 보호 요청: 원문 저장 안 함]",
                            },
                            {"role": "assistant", "text": blocked},
                        ]
                    )[-16:]
                    sessions.save(user, state)
                    return simple_text(blocked)
                return "" if state else simple_text(blocked)
            knowledge = KnowledgeStore(ROOT / "knowledge/interviews.json")
            public_reply = public_policy_response(text, knowledge.official)
            if public_reply:
                if state:
                    if state["bubble_count"] >= 10:
                        return ""
                    state["bubble_count"] += 1
                    sessions.save(user, state)
                return simple_text(public_reply)
            if not state:
                return "상담 TC ID를 먼저 알려주세요. 연습에서는 공개 TC 15개만 사용할 수 있습니다."
            if state["bubble_count"] >= 10:
                return ""
            state["history"] = (
                state["history"] + [{"role": "user", "text": text[:2000]}]
            )[-16:]
            targets = set(re.findall(r"(?<!\d)\d{9}(?!\d)", text))
            if len(targets) == 1:
                target = targets.pop()
                if state["target"] != target:
                    state.update(
                        target=target,
                        target_verified=False,
                        evidence={},
                        pending=None,
                        confirmed_digest=None,
                    )
            token = os.getenv("AITOP100_ACTION_TOKEN", "")
            if not token:
                raise ActionError("ACTION_TOKEN_MISSING")
            gate = PolicyGate(knowledge)
            budget = Budget(
                seconds=float(os.getenv("REQUEST_DEADLINE_SECONDS", "15")),
                cost_usd=float(os.getenv("REQUEST_COST_USD", ".02")),
            )
            limiter = CallLimiter(state_dir / "calls.sqlite3", token)
            client = ActionClient(
                token,
                state["tc_id"],
                limiter,
                deadline=time.monotonic() + budget.seconds,
                gate=gate,
                live_writes=os.getenv("CS_LIVE_POST_APPROVED", "false") == "true",
            )
            pending = state.get("pending")
            if pending and text.strip() == "확인 " + pending["digest"][:8]:
                if pending["operation"] == "API-24":
                    raise ActionError("DELIVERY_STATUS_INTEGRATION_UNVERIFIED")
                state["confirmed_digest"] = pending["digest"]
                permit = gate.issue(state, pending["operation"], pending["request"])
                result = await client.call(
                    pending["operation"], pending["request"], permit=permit
                )
                receipt = result.model_dump(mode="json")
                state["receipts"].append(receipt)
                state["pending"] = None
                rid = receipt.get(
                    "request_id",
                    receipt.get(
                        "refund_id",
                        receipt.get("escalation_id", receipt.get("memo_id", "")),
                    ),
                )
                response = f"요청이 접수되었습니다. 접수번호: {rid}. 실제 환불·배송·변경 처리가 완료된 것은 아닙니다."
            else:
                llm = configured_llm(budget)
                response = await CSAgent(client, state, gate, llm).run(text)
        except ActionError as exc:
            response = {
                "ACTION_TOKEN_MISSING": "액션 API 연결 설정이 없어 조회·접수를 진행하지 못했습니다.",
                "POLICY_MISSING_OR_CONFLICT": "검증된 정책이 없거나 충돌하여 접수하지 않았습니다. 담당자 확인이 필요합니다.",
                "LIVE_POST_NOT_APPROVED": "실제 접수 기능이 아직 승인되지 않아 요청을 전송하지 않았습니다.",
                "PUBLIC_TC_REQUIRED": "연습에서는 공개 TC ID만 사용할 수 있습니다.",
            }.get(
                exc.code,
                "요청의 대상·본인 확인 또는 호출 한도를 확인해야 합니다. 처리 완료를 안내할 수 없습니다.",
            )
        except Exception:
            response = "상담 연결을 확인하지 못했습니다. 확인되지 않은 결과나 정책을 안내하지 않겠습니다."
        finally:
            if client:
                await client.close()
            if llm:
                try:
                    await asyncio.wait_for(llm.close(), 1)
                except Exception:
                    pass
        response = simple_text(response)
        if state:
            state["bubble_count"] += 1
            state["history"].append({"role": "assistant", "text": response})
            sessions.save(user, state)
        return response


async def reply(text, data):
    try:
        deadline = float(os.getenv("REQUEST_DEADLINE_SECONDS", "15"))
        if not 0 < deadline <= 50:
            raise ValueError("deadline out of range")
        return await asyncio.wait_for(_reply(text, data), deadline)
    except TimeoutError:
        return "요청 시간이 초과되어 추가 호출을 중단했습니다. 실제 처리 완료는 확인되지 않았습니다."
    except ValueError:
        return "요청 시간 설정을 확인해야 합니다. 접수하지 않았습니다."
