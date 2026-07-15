"""
LangGraph agent orchestrating the 5 CRM tools.
Each tool's logic is driven by LLM interpretation, not hardcoded string matching.
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Any, Literal
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END

from sqlalchemy.orm import Session
from models import HCP, Interaction, ComplianceFlag, FollowUp
from config import LLM_MODEL, LLM_API_KEY, COMPLIANCE_RULES

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("agent")

# Initialize LLM
# Router uses temperature=0 — routing/classification needs to be deterministic,
# the same message should never get routed to a different tool on a different turn.
llm = ChatGroq(model=LLM_MODEL, api_key=LLM_API_KEY, temperature=0.2)
llm_router = ChatGroq(model=LLM_MODEL, api_key=LLM_API_KEY, temperature=0)


# ============================================================================
# Tool Implementations (LLM-driven logic)
# ============================================================================

def tool_update_hcp(db: Session, hcp_id: int, raw_message: str) -> dict:
    log.info(f"[TOOL:update_hcp] START hcp_id={hcp_id} message={raw_message!r}")
    hcp = db.query(HCP).filter(HCP.id == hcp_id).first()
    if not hcp:
        log.warning(f"[TOOL:update_hcp] FAILED — HCP {hcp_id} not found")
        return {"error": "HCP not found"}

    update_prompt = f"""
The rep wants to update the HCP's profile information.

Current HCP profile:
- name: {hcp.name}
- specialty: {hcp.specialty}
- license_number: {hcp.license_number}
- license_status: {hcp.license_status}
- organization: {hcp.organization}
- email: {hcp.email}
- phone: {hcp.phone}

Rep's message: "{raw_message}"

Extract ONLY the fields the rep explicitly wants changed. For every field NOT mentioned, output
JSON null — do not restate the old value, do not invent a value, do not output placeholder text.
Only put an actual new value (a real name, number, or address) in a field, or null.

Example:
Message: "his email changed to newaddress@clinic.com"
Output: {{"name": null, "specialty": null, "license_number": null, "license_status": null, "organization": null, "email": "newaddress@clinic.com", "phone": null}}

Return valid JSON only, no explanation, no markdown fences:
{{
  "name": null,
  "specialty": null,
  "license_number": null,
  "license_status": null,
  "organization": null,
  "email": null,
  "phone": null
}}
"""
    response = llm.invoke(update_prompt)
    try:
        changes = json.loads(response.content)
    except json.JSONDecodeError:
        log.error(f"[TOOL:update_hcp] FAILED — could not parse LLM response: {response.content!r}")
        return {"error": "Could not parse update instructions"}

    log.info(f"[TOOL:update_hcp] LLM proposed changes={changes}")

    # Guard against the model echoing placeholder/schema text back as a "value"
    _PLACEHOLDER_VALUES = {
        "new value or null", "new value", "null", "none", "n/a", "na",
        "unchanged", "no change", "not mentioned", "not specified", "",
    }

    def _is_valid_value(v):
        if not isinstance(v, str):
            return False
        return v.strip().lower() not in _PLACEHOLDER_VALUES

    updated_fields = []
    try:
        if _is_valid_value(changes.get("name")):
            hcp.name = changes["name"]; updated_fields.append("name")
        if _is_valid_value(changes.get("specialty")):
            hcp.specialty = changes["specialty"]; updated_fields.append("specialty")
        if _is_valid_value(changes.get("license_number")):
            hcp.license_number = changes["license_number"]; updated_fields.append("license_number")
        if _is_valid_value(changes.get("license_status")):
            hcp.license_status = changes["license_status"]; updated_fields.append("license_status")
        if _is_valid_value(changes.get("organization")):
            hcp.organization = changes["organization"]; updated_fields.append("organization")
        if _is_valid_value(changes.get("email")):
            hcp.email = changes["email"]; updated_fields.append("email")
        if _is_valid_value(changes.get("phone")):
            hcp.phone = changes["phone"]; updated_fields.append("phone")

        if updated_fields:
            hcp.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(hcp)
            log.info(f"[TOOL:update_hcp] SUCCESS — updated fields={updated_fields} for hcp_id={hcp_id}")
        else:
            log.info(f"[TOOL:update_hcp] No fields changed for hcp_id={hcp_id}")
    except Exception as e:
        db.rollback()
        log.error(f"[TOOL:update_hcp] FAILED — DB error: {e}")
        return {"error": str(e), "tool": "update_hcp"}

    return {
        "tool": "update_hcp",
        "status": "success",
        "updated_fields": updated_fields,
        "message": f"HCP profile updated: {', '.join(updated_fields)}" if updated_fields else "No changes detected",
    }


def tool_log_interaction(db: Session, hcp_id: int, raw_message: str) -> dict:
    log.info(f"[TOOL:log_interaction] START hcp_id={hcp_id} message={raw_message!r}")
    hcp = db.query(HCP).filter(HCP.id == hcp_id).first()
    if not hcp:
        log.warning(f"[TOOL:log_interaction] FAILED — HCP {hcp_id} not found")
        return {"error": "HCP not found"}

    extraction_prompt = f"""
    Analyze this rep's message about an HCP interaction and extract structured data.

    HCP: {hcp.name}
    Message: "{raw_message}"

    Extract:
    - interaction_type: one of call, email, meeting, other
    - sentiment: one of positive, neutral, negative
    - key_discussion_points: concise summary, under 200 chars
    - materials_shared: PRINTED/DIGITAL materials only — brochures, pamphlets, PDFs, studies,
      leave-behinds. NEVER put a drug sample or a sample count here. Empty list [] if none
      mentioned.
    - samples_provided: PHYSICAL DRUG SAMPLES only, list of objects, ALWAYS in this exact shape:
      {{"item": "<product name if the rep named one, otherwise exactly the word 'sample'>", "quantity": <number>}}
      The "item" field must be a product name or the single word "sample" — never a phrase like
      "2 samples" or "some samples". The count goes ONLY in "quantity", as a plain integer.
      Empty list [] only if no samples are mentioned at all.

    Worked examples:

    Message: "met with him today, went well, left him 3 samples of the new formulation"
    Output:
    {{
      "interaction_type": "meeting",
      "sentiment": "positive",
      "key_discussion_points": "Discussed new formulation, meeting went well",
      "materials_shared": [],
      "samples_provided": [{{"item": "new formulation", "quantity": 3}}]
    }}

    Message: "had a call with dr sharma, he's on board with the new drug, gave him 2 samples"
    Output:
    {{
      "interaction_type": "call",
      "sentiment": "positive",
      "key_discussion_points": "Dr. Sharma is on board with the new drug",
      "materials_shared": [],
      "samples_provided": [{{"item": "sample", "quantity": 2}}]
    }}

    Now extract from the rep's actual message above. Return valid JSON only, no explanation,
    no markdown fences:
    {{
      "interaction_type": "...",
      "sentiment": "...",
      "key_discussion_points": "...",
      "materials_shared": [...],
      "samples_provided": [...]
    }}
    """

    response = llm.invoke(extraction_prompt)
    try:
        extracted = json.loads(response.content)
        log.info(f"[TOOL:log_interaction] LLM extracted={extracted}")
    except json.JSONDecodeError:
        log.warning(f"[TOOL:log_interaction] JSON parse failed, using fallback. Raw={response.content!r}")
        extracted = {
            "interaction_type": "call",
            "sentiment": "neutral",
            "key_discussion_points": raw_message[:200],
            "materials_shared": [],
            "samples_provided": [],
        }

    try:
        interaction = Interaction(
            hcp_id=hcp_id,
            interaction_type=extracted.get("interaction_type", "call"),
            sentiment=extracted.get("sentiment", "neutral"),
            key_discussion_points=extracted.get("key_discussion_points"),
            materials_shared=extracted.get("materials_shared", []),
            samples_provided=extracted.get("samples_provided", []),
            raw_notes=raw_message,
            date=datetime.utcnow(),
        )
        db.add(interaction)
        db.commit()
        db.refresh(interaction)
        log.info(f"[TOOL:log_interaction] SUCCESS — created interaction id={interaction.id} hcp_id={hcp_id} type={interaction.interaction_type} sentiment={interaction.sentiment}")
    except Exception as e:
        db.rollback()
        log.error(f"[TOOL:log_interaction] FAILED — DB error: {e}")
        return {"error": str(e), "tool": "log_interaction"}

    return {
        "tool": "log_interaction",
        "status": "success",
        "interaction_id": interaction.id,
        "hcp_id": hcp_id,
        "extracted_fields": extracted,
        "message": f"Logged interaction with {hcp.name}",
    }


def tool_edit_interaction(db: Session, interaction_id: int, correction_message: str) -> dict:
    log.info(f"[TOOL:edit_interaction] START interaction_id={interaction_id} message={correction_message!r}")
    interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if not interaction:
        log.warning(f"[TOOL:edit_interaction] FAILED — interaction {interaction_id} not found")
        return {"error": "Interaction not found"}

    log.info(f"[TOOL:edit_interaction] Current state: sentiment={interaction.sentiment} discussion={interaction.key_discussion_points!r}")

    diff_prompt = f"""
    The rep is correcting or adding detail to their previously logged interaction. Compare the
    correction against the CURRENT stored state below and output the FULL new value for any
    field that should change — not just the delta.

    Current stored state:
    - key_discussion_points: {interaction.key_discussion_points}
    - materials_shared: {json.dumps(interaction.materials_shared)}
    - samples_provided: {json.dumps(interaction.samples_provided)}
    - sentiment: {interaction.sentiment}

    Rep's correction: "{correction_message}"

    Rules:
    - If the correction changes a sample quantity (e.g. "actually it was 5 not 3", "make that 5
      samples"), update ONLY the quantity in samples_provided. If samples_provided currently has
      exactly one entry, apply the correction to it even if the correction doesn't repeat the
      product name — and KEEP the existing "item" name exactly as it was. Never replace an
      existing specific item name (e.g. "new formulation") with the generic word "sample" unless
      the rep never named a product in the first place.
    - If samples_provided is currently EMPTY but the correction clearly states a sample count
      (e.g. "forgot to say I gave him 3 samples"), create a new entry:
      {{"item": "sample", "quantity": <n>}}.
    - samples_provided and materials_shared, if changed, must be the COMPLETE new list, not a
      partial patch.
    - Only include an actual new value for fields that truly change. Use null for anything unchanged.

    Worked example:
    Current samples_provided: [{{"item": "new formulation", "quantity": 3}}]
    Correction: "actually it was 5 samples not 3, my bad"
    Output:
    {{"key_discussion_points": null, "materials_shared": null, "samples_provided": [{{"item": "new formulation", "quantity": 5}}], "sentiment": null}}

    Return valid JSON only, no explanation, no markdown fences:
    {{
      "key_discussion_points": "...",
      "materials_shared": [...],
      "samples_provided": [...],
      "sentiment": "..."
    }}
    """

    response = llm.invoke(diff_prompt)
    try:
        changes = json.loads(response.content)
        log.info(f"[TOOL:edit_interaction] LLM proposed changes={changes}")
    except json.JSONDecodeError:
        log.warning(f"[TOOL:edit_interaction] JSON parse failed. Raw={response.content!r}")
        changes = {}

    try:
        patched = []
        if changes.get("key_discussion_points"):
            interaction.key_discussion_points = changes["key_discussion_points"]
            patched.append("key_discussion_points")
        if changes.get("materials_shared") is not None:
            interaction.materials_shared = changes["materials_shared"]
            patched.append("materials_shared")
        if changes.get("samples_provided") is not None:
            interaction.samples_provided = changes["samples_provided"]
            patched.append("samples_provided")
        if changes.get("sentiment"):
            interaction.sentiment = changes["sentiment"]
            patched.append("sentiment")

        interaction.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(interaction)
        log.info(f"[TOOL:edit_interaction] SUCCESS — patched fields={patched} on interaction_id={interaction_id}")
    except Exception as e:
        db.rollback()
        log.error(f"[TOOL:edit_interaction] FAILED — DB error: {e}")
        return {"error": str(e), "tool": "edit_interaction"}

    return {
        "tool": "edit_interaction",
        "status": "success",
        "interaction_id": interaction_id,
        "patched_fields": patched,
        "changes": changes,
        "message": "Interaction updated",
    }


def tool_search_interaction_history(db: Session, hcp_id: int) -> dict:
    log.info(f"[TOOL:search_interaction_history] START hcp_id={hcp_id}")
    interactions = (
        db.query(Interaction)
        .filter(Interaction.hcp_id == hcp_id)
        .order_by(Interaction.date.desc())
        .limit(5)
        .all()
    )
    log.info(f"[TOOL:search_interaction_history] Found {len(interactions)} interaction(s) for hcp_id={hcp_id}")

    if not interactions:
        return {
            "tool": "search_interaction_history",
            "status": "success",
            "briefing": "No prior interactions found for this HCP.",
            "interaction_count": 0,
        }

    history_text = "\n".join(
        [
            f"- {i.date.strftime('%Y-%m-%d')}: {i.interaction_type.upper()} | "
            f"Sentiment: {i.sentiment} | Points: {i.key_discussion_points}"
            for i in interactions
        ]
    )

    summary_prompt = f"""
    Summarize this HCP's interaction history into a 2-3 sentence pre-visit briefing:
    
    {history_text}
    
    Be concise and highlight patterns, concerns, or positive relationships.
    """

    response = llm.invoke(summary_prompt)
    briefing = response.content
    log.info(f"[TOOL:search_interaction_history] SUCCESS — briefing generated ({len(briefing)} chars)")

    return {
        "tool": "search_interaction_history",
        "status": "success",
        "briefing": briefing,
        "interaction_count": len(interactions),
    }


def tool_schedule_follow_up(db: Session, hcp_id: int, chat_message: str, interaction_id: Optional[int] = None) -> dict:
    log.info(f"[TOOL:schedule_follow_up] START hcp_id={hcp_id} interaction_id={interaction_id} message={chat_message!r}")

    schedule_prompt = f"""
    The rep mentioned a follow-up commitment. Extract the concrete action and when it's due.

    Message: "{chat_message}"

    Today's reference date/time (UTC): {datetime.utcnow().isoformat()}

    Extract:
    - action: a short, SPECIFIC description of what needs to happen, in your own words based on
      the message. NEVER just "Follow up" on its own — always say what the follow-up actually is.
    - due_date: parse into an ISO datetime.
      - If the rep gives a specific day or relative date ("by friday", "next monday", "in 3
        days"), calculate the real date from today's reference date above.
      - If the trigger is an EVENT rather than a date ("once the new trial results are out",
        "after his license renews"), there is no fixed date — return null for due_date and put
        the trigger condition inside the action text instead.

    Worked examples:
    Message: "remind me to send the brochure by friday"
    Output: {{"action": "Send the brochure", "due_date": "<upcoming Friday, ISO format>"}}

    Message: "gotta call him back once the new trial results are out"
    Output: {{"action": "Call back once the new trial results are out", "due_date": null}}

    Return valid JSON only, no explanation, no markdown fences:
    {{
      "action": "...",
      "due_date": "..." 
    }}
    """

    response = llm.invoke(schedule_prompt)
    try:
        parsed = json.loads(response.content)
        action = parsed.get("action", "Follow up")
        due_date_str = parsed.get("due_date")
        due_date = datetime.fromisoformat(due_date_str) if due_date_str else datetime.utcnow() + timedelta(days=7)
        log.info(f"[TOOL:schedule_follow_up] LLM parsed action={action!r} due_date={due_date}")
    except (json.JSONDecodeError, ValueError) as e:
        log.warning(f"[TOOL:schedule_follow_up] Parse failed ({e}), using defaults")
        action = "Follow up"
        due_date = datetime.utcnow() + timedelta(days=7)

    try:
        follow_up = FollowUp(
            hcp_id=hcp_id,
            interaction_id=interaction_id,
            action=action,
            due_date=due_date,
            status="pending",
        )
        db.add(follow_up)
        db.commit()
        db.refresh(follow_up)
        log.info(f"[TOOL:schedule_follow_up] SUCCESS — created follow_up id={follow_up.id} action={action!r} due={follow_up.due_date.isoformat()}")
    except Exception as e:
        db.rollback()
        log.error(f"[TOOL:schedule_follow_up] FAILED — DB error: {e}")
        return {"error": str(e), "tool": "schedule_follow_up"}

    return {
        "tool": "schedule_follow_up",
        "status": "success",
        "follow_up_id": follow_up.id,
        "action": action,
        "due_date": follow_up.due_date.isoformat(),
        "message": f"Follow-up scheduled: {action}",
    }


def tool_flag_compliance(db: Session, interaction_id: int) -> dict:
    log.info(f"[TOOL:flag_compliance] START interaction_id={interaction_id}")
    interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if not interaction:
        log.warning(f"[TOOL:flag_compliance] FAILED — interaction {interaction_id} not found")
        return {"error": "Interaction not found"}

    log.info(f"[TOOL:flag_compliance] Checking: discussion={interaction.key_discussion_points!r} samples={interaction.samples_provided}")

    # Deterministic check: sample count is a hard numeric threshold, don't leave arithmetic
    # on nested quantity fields to the LLM — compute it directly.
    def _total_samples(samples_provided):
        total = 0
        for s in samples_provided or []:
            if isinstance(s, dict):
                try:
                    total += int(s.get("quantity", 1) or 1)
                except (TypeError, ValueError):
                    total += 1
            else:
                total += 1
        return total

    sample_total = _total_samples(interaction.samples_provided)
    max_samples = COMPLIANCE_RULES["max_samples_per_interaction"]
    log.info(f"[TOOL:flag_compliance] Computed sample_total={sample_total} (max allowed={max_samples})")

    deterministic_violations = []
    if sample_total > max_samples:
        deterministic_violations.append({
            "flag_type": "excess_samples",
            "reason": f"{sample_total} samples provided, exceeds max of {max_samples} per interaction",
            "severity": "critical" if sample_total > max_samples * 2 else "warning",
        })

    compliance_prompt = f"""
    Check this interaction for QUALITATIVE compliance issues only — the sample-count rule is
    already handled separately, do not re-check sample quantities.

    Rule — flag any mention of these restricted topics: {', '.join(COMPLIANCE_RULES['flagged_keywords'])}
    (this includes indirect references, not just the exact words — e.g. discussing a use of the
    drug outside its approved indication counts as "off-label" even if that word isn't used).

    Interaction:
    - Discussion: {interaction.key_discussion_points}
    - Materials: {json.dumps(interaction.materials_shared)}
    - Raw notes: {interaction.raw_notes}

    List any violations of the restricted-topic rule only. Return valid JSON only, no markdown
    fences:
    {{
      "violations": [
        {{"flag_type": "...", "reason": "...", "severity": "info|warning|critical"}}
      ]
    }}
    """

    response = llm.invoke(compliance_prompt)
    try:
        compliance_result = json.loads(response.content)
        llm_violations = compliance_result.get("violations", [])
        log.info(f"[TOOL:flag_compliance] LLM found {len(llm_violations)} qualitative violation(s): {llm_violations}")
    except json.JSONDecodeError:
        log.warning(f"[TOOL:flag_compliance] JSON parse failed. Raw={response.content!r}")
        llm_violations = []

    violations = deterministic_violations + llm_violations
    log.info(f"[TOOL:flag_compliance] Total violations={len(violations)} (deterministic={len(deterministic_violations)}, llm={len(llm_violations)})")

    created_flags = []
    try:
        for violation in violations:
            flag = ComplianceFlag(
                hcp_id=interaction.hcp_id,
                interaction_id=interaction_id,
                flag_type=violation.get("flag_type", "generic"),
                reason=violation.get("reason", ""),
                severity=violation.get("severity", "warning"),
                resolved=False,
            )
            db.add(flag)
            created_flags.append(flag)
        db.commit()
        log.info(f"[TOOL:flag_compliance] SUCCESS — created {len(created_flags)} flag(s) for interaction_id={interaction_id}")
    except Exception as e:
        db.rollback()
        log.error(f"[TOOL:flag_compliance] FAILED — DB error: {e}")
        return {"error": str(e), "tool": "flag_compliance"}

    return {
        "tool": "flag_compliance",
        "status": "success",
        "interaction_id": interaction_id,
        "violations_found": len(created_flags),
        "flags": [
            {"flag_id": f.id, "type": f.flag_type, "reason": f.reason, "severity": f.severity}
            for f in created_flags
        ],
        "message": f"Compliance check complete: {len(created_flags)} flag(s)" if created_flags else "No compliance issues",
    }


# ============================================================================
# LangGraph State & Agent
# ============================================================================

from typing import TypedDict

VALID_TOOLS = {
    "log_interaction",
    "edit_interaction",
    "search_interaction_history",
    "schedule_follow_up",
    "flag_compliance",
    "update_hcp",
    "none",
}


class AgentState(TypedDict):
    """State passed through the graph."""
    hcp_id: int
    user_message: str
    db: Session
    current_interaction_id: Optional[int]
    messages: List[dict]
    tool_results: List[dict]
    form_state: dict
    pending_tools: List[str]
    agent_reply: str  # pre-written reply from router — avoids a second LLM call


def router_node(state: AgentState) -> AgentState:
    """
    Router + reply generator in one LLM call.
    Decides which tools to invoke AND writes the reply text up-front.
    """
    db = state["db"]
    hcp = db.query(HCP).filter(HCP.id == state["hcp_id"]).first()

    context = f"""You are an AI-first CRM assistant helping pharmaceutical sales representatives log and manage Healthcare Professional (HCP) relationships.

You are speaking to the SALES REPRESENTATIVE. The selected HCP is a third party, not the user.

Reps talk to you the way they'd talk to a human assistant — casually, in plain English, describing what actually happened. They will almost NEVER say a tool name or use formal keywords. Your job is to understand their INTENT, not match specific phrases.

Current HCP:
- Name: {hcp.name if hcp else "Unknown"}
- HCP ID: {state["hcp_id"]}

Current Interaction ID:
{state.get("current_interaction_id") or "None"}

----------------------------------------------------
AVAILABLE TOOLS - with realistic examples of how reps actually phrase these
----------------------------------------------------

1. log_interaction - rep is describing a visit/call/email that just happened.
Examples: "met with him today, went well, left some samples"
          "had a call with her about the new dosage study"
          "quick chat at the conference, she seemed interested"
          "dropped off brochures at the clinic this morning"

2. edit_interaction - rep is correcting or adding detail to what was JUST logged.
Examples: "actually it was 3 samples not 5"
          "oh and I also gave him the pamphlet, forgot to mention"
          "wait no, he was more neutral than positive about it"
          "change that to a phone call, not in-person"

3. update_hcp - rep is giving new contact/profile info about the HCP, not about a visit.
Examples: "his email changed to newaddress@clinic.com"
          "she moved to a new hospital, it's now Fortis"
          "his license got renewed, number is ABC123"

4. search_interaction_history - rep wants context before/about a visit.
Examples: "what did we talk about last time?"
          "give me a briefing before I go see him"
          "has she mentioned any concerns before?"

5. schedule_follow_up - rep mentions something to do in the future.
Examples: "remind me to send the samples next week"
          "I'll follow up with her Monday"
          "need to call him back once the new study drops"

6. flag_compliance - explicit compliance/regulatory check request, or you notice something
that clearly warrants a check (e.g. off-label mention, unusually high sample count) right
after logging/editing an interaction.

7. none - greetings, thanks, "who are you", "what can you do", general chit-chat, or a
question about the CRM itself. Answer naturally, no tool call.

----------------------------------------------------
HOW TO DECIDE
----------------------------------------------------

- Focus on what the rep is trying to accomplish, not whether they used a specific word.
- If a message clearly describes a real interaction, log it - don't wait for a "trigger phrase".
- HARD RULE: do NOT log_interaction if the message has no concrete, checkable content — no
  discussion topic, no outcome, no samples/materials mentioned. Vague filler like "same as
  usual", "the usual", "nothing new", "you know how it is" is NOT enough to create a record.
  Fabricating interaction details from a vague message is worse than asking a follow-up
  question. In that case, choose "none" and ask the rep what specifically happened.
- If it's a correction/addition to something just logged, edit it.
- HARD RULE: if a current_interaction_id exists (see "Current Interaction ID" above) and the
  rep's message reads as an addendum, afterthought, or correction to something already logged —
  signalled by openers like "oh also", "forgot to", "actually", "wait", "correction", "meant to
  say", "also he/she" — this is ALWAYS edit_interaction, NEVER log_interaction. Only use
  log_interaction when the rep is clearly describing a SEPARATE visit/call/meeting that has not
  been logged yet (a new date, a new occasion, "then later I also met with...").
- Multiple things can be true at once - e.g. a message can BOTH log an interaction AND set
  a follow-up. In that case return both tools in tools_to_call, in the order they should run.
- Only pick "none" when there's genuinely no CRM-relevant content (greetings, thanks, meta
  questions about the assistant, or a message too vague to act on).
- If you're unsure between two tools, prefer the one that best matches what actually happened
  over the one that matches specific keywords.
- Never refer to the sales representative as the HCP.
- Do not repeatedly greet the user.

----------------------------------------------------
FEW-SHOT EXAMPLES
----------------------------------------------------

Message: "went well today, he's excited about the new formulation, gave him 2 samples"
-> tools_to_call: [log_interaction]

Message: "same as usual"
-> tools_to_call: [none]
   (no concrete detail — ask what actually happened instead of inventing a record)

Message: "sorry, meant 4 samples not 2"
-> tools_to_call: [edit_interaction]

Message: "oh also he asked for the dosage study pdf, forgot to add that"
-> tools_to_call: [edit_interaction]
   (this is an addendum to the interaction just logged, not a new visit)

Message: "his new number is 98765-43210"
-> tools_to_call: [update_hcp]

Message: "what's the history with this guy"
-> tools_to_call: [search_interaction_history]

Message: "logged the call, also remind me to send the study PDF in 3 days"
-> tools_to_call: [log_interaction, schedule_follow_up]

Message: "hey what can you help me with"
-> tools_to_call: [none]

----------------------------------------------------

Rep's Message:

"{state["user_message"]}"

----------------------------------------------------

Respond ONLY with valid JSON, no markdown fences, no explanation outside the JSON.

{{
  "reasoning": "...",
  "tools_to_call": [
    {{
      "tool": "tool_name"
    }}
  ],
  "reply": "..."
}}
    """
    response = llm_router.invoke(context)

    try:
        plan = json.loads(response.content)
        tools_to_call = plan.get("tools_to_call", [])
        agent_reply = plan.get("reply", "Done.")
        log.info(f"[ROUTER] reasoning={plan.get('reasoning', '')!r}")
    except json.JSONDecodeError:
        log.warning(f"[ROUTER] JSON parse failed. Raw={response.content!r}")
        tools_to_call = [{"tool": "none"}]
        agent_reply = "Got it."

    pending = [t.get("tool") for t in tools_to_call if t.get("tool") in VALID_TOOLS]
    if not pending:
        pending = ["none"]

    log.info(f"[ROUTER] message={state['user_message']!r} → pending_tools={pending}")
    return {**state, "pending_tools": pending, "agent_reply": agent_reply}


def pick_next_tool(state: AgentState) -> str:
    """
    Conditional edge: returns the name of the next tool node to run,
    or 'final' when the queue is empty.
    """
    pending = state.get("pending_tools", [])
    if not pending:
        return "final"
    return pending[0]


def _pop_tool(state: AgentState) -> AgentState:
    """Helper: remove the first tool from the pending queue."""
    return {**state, "pending_tools": state["pending_tools"][1:]}


def execute_log_interaction(state: AgentState) -> AgentState:
    """Execute log_interaction tool."""
    result = tool_log_interaction(
        state["db"],
        state["hcp_id"],
        state["user_message"]
    )

    state = _pop_tool(state)

    # Update state with the newly created interaction
    state = {
        **state,
        "tool_results": state["tool_results"] + [result],
        "current_interaction_id": result.get(
            "interaction_id",
            state.get("current_interaction_id")
        ),
    }

    # Automatically run compliance check after every logged interaction
    state = execute_flag_compliance(state)

    return state
def execute_edit_interaction(state: AgentState) -> AgentState:
    """Execute edit_interaction tool."""
    state = _pop_tool(state)

    if not state.get("current_interaction_id"):
        return {
            **state,
            "tool_results": state["tool_results"] + [
                {"error": "No current interaction to edit"}
            ],
        }

    result = tool_edit_interaction(
        state["db"],
        state["current_interaction_id"],
        state["user_message"],
    )

    state = {
        **state,
        "tool_results": state["tool_results"] + [result],
    }

    # Automatically run compliance after editing
    state = execute_flag_compliance(state)

    return state

def execute_search_interaction_history(state: AgentState) -> AgentState:
    """Execute search_interaction_history tool."""
    state = _pop_tool(state)
    result = tool_search_interaction_history(state["db"], state["hcp_id"])
    return {**state, "tool_results": state["tool_results"] + [result]}


def execute_schedule_follow_up(state: AgentState) -> AgentState:
    """Execute schedule_follow_up tool."""
    state = _pop_tool(state)
    result = tool_schedule_follow_up(
        state["db"],
        state["hcp_id"],
        state["user_message"],
        state.get("current_interaction_id"),
    )
    return {**state, "tool_results": state["tool_results"] + [result]}


def execute_flag_compliance(state: AgentState) -> AgentState:
    """Execute flag_compliance tool."""

    # Only pop if this tool was actually queued by the router
    if (
        state.get("pending_tools")
        and state["pending_tools"][0] == "flag_compliance"
    ):
        state = _pop_tool(state)
    result = tool_flag_compliance(state["db"], state["current_interaction_id"])
    return {**state, "tool_results": state["tool_results"] + [result]}


def execute_none(state: AgentState) -> AgentState:
    """No-op tool for conversational/non-CRM messages."""
    state = _pop_tool(state)
    return state


def execute_update_hcp(state: AgentState) -> AgentState:
    """Execute update_hcp tool."""
    state = _pop_tool(state)
    result = tool_update_hcp(state["db"], state["hcp_id"], state["user_message"])
    return {**state, "tool_results": state["tool_results"] + [result]}


def final_node(state: AgentState) -> AgentState:
    """
    Build the reply from ACTUAL tool results, never from the router's pre-written guess.
    The router's agent_reply is only used when no tools ran at all (pure conversation),
    since there's nothing to verify in that case.
    """
    results = state["tool_results"]

    if not results:
        reply = state.get("agent_reply") or "Done."
        return {
            **state,
            "messages": state["messages"] + [{"role": "assistant", "content": reply}],
        }

    # search_interaction_history: the briefing IS the reply
    for result in results:
        if result.get("tool") == "search_interaction_history" and "briefing" in result:
            return {
                **state,
                "messages": state["messages"] + [{"role": "assistant", "content": result["briefing"]}],
            }

    # Ground the reply in what each tool actually reported back
    lines = []
    for r in results:
        if "error" in r:
            lines.append(f"⚠️ {r.get('tool', 'that step')} failed: {r['error']}")
        else:
            lines.append(r.get("message", f"{r.get('tool', 'step')} completed"))

    reply = " ".join(lines) if lines else "Done."
    return {
        **state,
        "messages": state["messages"] + [{"role": "assistant", "content": reply}],
    }


# Build the graph
def build_agent_graph():
    """Construct the LangGraph workflow."""
    graph = StateGraph(AgentState)

    # Nodes
    graph.add_node("router", router_node)
    graph.add_node("log_interaction", execute_log_interaction)
    graph.add_node("edit_interaction", execute_edit_interaction)
    graph.add_node("update_hcp", execute_update_hcp)
    graph.add_node("search_interaction_history", execute_search_interaction_history)
    graph.add_node("schedule_follow_up", execute_schedule_follow_up)
    graph.add_node("flag_compliance", execute_flag_compliance)
    graph.add_node("none", execute_none)
    graph.add_node("final", final_node)

    # Entry
    graph.add_edge(START, "router")

    all_destinations = {
        "log_interaction": "log_interaction",
        "edit_interaction": "edit_interaction",
        "update_hcp": "update_hcp",
        "search_interaction_history": "search_interaction_history",
        "schedule_follow_up": "schedule_follow_up",
        "flag_compliance": "flag_compliance",
        "none": "none",
        "final": "final",
    }

    # Router dispatches to the first tool via conditional edge
    graph.add_conditional_edges("router", pick_next_tool, all_destinations)

    # After each tool, loop back through pick_next_tool to run the next queued tool
    for tool_node in [
        "log_interaction",
        "edit_interaction",
        "update_hcp",
        "search_interaction_history",
        "schedule_follow_up",
        "flag_compliance",
        "none",
    ]:
        graph.add_conditional_edges(tool_node, pick_next_tool, all_destinations)

    graph.add_edge("final", END)

    return graph.compile()


# Global agent instance
agent_graph = build_agent_graph()


def process_chat_message(hcp_id: int, user_message: str, db: Session) -> dict:
    """
    Public API: process a user message through the agent.
    Returns updated form state + agent response + tools_executed.
    """
    log.info(f"[PROCESS] hcp_id={hcp_id} message={user_message!r}")

    # Always seed current_interaction_id from the most recent interaction in DB
    recent = (
        db.query(Interaction)
        .filter(Interaction.hcp_id == hcp_id)
        .order_by(Interaction.date.desc())
        .first()
    )
    current_interaction_id = recent.id if recent else None
    log.info(f"[PROCESS] seeded current_interaction_id={current_interaction_id}")

    initial_state: AgentState = {
        "hcp_id": hcp_id,
        "user_message": user_message,
        "db": db,
        "current_interaction_id": current_interaction_id,
        "messages": [{"role": "user", "content": user_message}],
        "tool_results": [],
        "form_state": {},
        "pending_tools": [],
        "agent_reply": "",
    }

    final_state = agent_graph.invoke(initial_state)

    # Build tools_executed summary from tool_results
    tools_executed = []
    for r in final_state["tool_results"]:
        if "error" in r:
            tools_executed.append({"tool": r.get("tool", "unknown"), "status": "error", "detail": r["error"]})
        else:
            entry = {"tool": r.get("tool", "unknown"), "status": r.get("status", "success")}
            if "interaction_id" in r:
                entry["interaction_id"] = r["interaction_id"]
            if "follow_up_id" in r:
                entry["follow_up_id"] = r["follow_up_id"]
            if "violations_found" in r:
                entry["flags_created"] = r["violations_found"]
            if "updated_fields" in r:
                entry["updated_fields"] = r["updated_fields"]
            if "patched_fields" in r:
                entry["patched_fields"] = r["patched_fields"]
            if "interaction_count" in r:
                entry["interaction_count"] = r["interaction_count"]
            tools_executed.append(entry)

    log.info(f"[PROCESS] tools_executed={tools_executed}")

    # Fetch updated form state
    hcp = db.query(HCP).filter(HCP.id == hcp_id).first()
    interaction_id = final_state.get("current_interaction_id") or current_interaction_id
    current_interaction = None
    if interaction_id:
        current_interaction = db.query(Interaction).filter(
            Interaction.id == interaction_id
        ).first()

    compliance_flags = db.query(ComplianceFlag).filter(
        ComplianceFlag.hcp_id == hcp_id,
        ComplianceFlag.resolved == False,
    ).all()

    follow_ups = db.query(FollowUp).filter(
        FollowUp.hcp_id == hcp_id,
        FollowUp.status == "pending",
    ).all()

    return {
        "agent_message": final_state["messages"][-1]["content"] if final_state["messages"] else "",
        "tools_executed": tools_executed,
        "form_state": {
            "hcp": hcp,
            "current_interaction": current_interaction,
            "compliance_flags": compliance_flags,
            "follow_ups": follow_ups,
        },
        "tool_results": final_state["tool_results"],
    }