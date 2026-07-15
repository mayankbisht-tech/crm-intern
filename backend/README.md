# HCP CRM LangGraph Agent

## Architecture

This backend implements a **LangGraph agent** that orchestrates **5 tools** to drive a read-only form on the frontend. The agent is the ONLY component allowed to mutate the left-side form state. Every tool's core logic is **LLM-driven**, not hardcoded.

### Core Principle
- **Left form is read-only** to the user: no direct field edits, no clicking checkboxes
- **Right chat drives everything**: rep types a message → agent interprets it → tools fire in sequence → form updates
- **No string matching**: all tool logic runs through the LLM (Claude 3.5 Sonnet via Anthropic API)

---

## The 5 Tools

### 1. `log_interaction`

**When it fires:** Rep describes a new interaction that just happened ("I called Dr. Smith and discussed our new formulation").

**Input:**
- `hcp_id` (int): ID of the HCP being discussed
- `raw_message` (str): The rep's natural-language description of the interaction

**What the LLM does:**
- Parse entity extraction: HCP name, interaction type (call/email/meeting), sentiment (positive/neutral/negative)
- Extract key discussion points (summarized in <200 chars)
- Identify materials shared (list of names/types)
- Identify samples provided (list with quantities if mentioned)

**Output (to DB):**
- Creates an `Interaction` record with all extracted fields
- Returns `interaction_id`, `extracted_fields`, and a confirmation message

**LangGraph routing logic:**
- Router LLM reads user message, checks for phrases like "I just called", "we discussed", "told them about"
- If detected, routes to `execute_log_interaction`

**Form impact:**
- New interaction appears in the "Current Interaction" section on left panel
- Fields populate: interaction type, sentiment, discussion points, materials, samples

---

### 2. `edit_interaction`

**When it fires:** Rep corrects something ("Actually, we talked about 3 samples, not 2"; "sentiment should be positive").

**Input:**
- `interaction_id` (int): ID of the interaction to correct
- `correction_message` (str): The rep's natural-language correction

**What the LLM does:**
- Diff the correction against the current state of the Interaction record
- Identify ONLY the fields that changed (key_discussion_points, materials_shared, samples_provided, sentiment)
- Return null for unchanged fields (no spurious overwrites)

**Output (to DB):**
- Patches only the changed fields in the `Interaction` record
- Other fields remain untouched
- Returns the diff + "Interaction updated" message

**LangGraph routing logic:**
- Router LLM checks if there's an active `current_interaction_id`
- Looks for correction keywords: "actually", "wait, I meant", "correction", "no that's wrong"
- Routes to `execute_edit_interaction` if found

**Form impact:**
- Left panel updates only the fields that changed
- User never sees partial/corrupted updates

---

### 3. `search_interaction_history`

**When it fires:** Rep asks for context ("What did we discuss with Dr. Smith last time?"; "Show me his history").

**Input:**
- `hcp_id` (int): ID of the HCP

**What the LLM does:**
- Query the last 5 interactions for this HCP
- Summarize into a 2-3 sentence "pre-visit briefing" highlighting patterns, concerns, or positive relationships
- LLM generates natural-language summary, not just raw data dump

**Output (to chat, NOT to form):**
- Returns `briefing` text + `interaction_count`
- Displayed in chat as an assistant message

**LangGraph routing logic:**
- Router LLM looks for query phrases: "what did we", "when was the last", "history", "previous", "last time"
- Routes to `execute_search_interaction_history`
- Does NOT mutate form state (this is read-only history context)

**Form impact:**
- None. This tool only informs the chat, not the form.

---

### 4. `schedule_follow_up`

**When it fires:** Rep commits to an action ("Send samples next week"; "I'll call her in 3 days").

**Input:**
- `hcp_id` (int)
- `chat_message` (str): The rep's commitment statement
- `interaction_id` (Optional[int]): Link to the interaction if one exists

**What the LLM does:**
- Parse natural-language timeframe (e.g., "next week" → +7 days from now)
- Extract the action (e.g., "send samples")
- Return `action` (string) + `due_date` (ISO datetime)

**Output (to DB):**
- Creates a `FollowUp` record with status="pending"
- Returns `follow_up_id`, `action`, `due_date`, confirmation message

**LangGraph routing logic:**
- Router LLM looks for commitment phrases: "I'll", "we'll send", "follow-up", "schedule", "next week", "in X days"
- Routes to `execute_schedule_follow_up`

**Form impact:**
- New follow-up appears in "Pending Follow-ups" section on left panel
- Shows action + due date

---

### 5. `flag_compliance`

**When it fires:** After logging or editing an interaction, check it against compliance rules.

**Input:**
- `interaction_id` (int): ID of the interaction to check

**What the LLM does:**
- Load compliance rules (max samples per interaction, flagged keywords like "off-label", "experimental")
- Read the interaction's discussion points, materials, samples, and raw notes
- Interpret against rules: are there off-label mentions? Too many samples? Risky materials?
- Return list of violations with `flag_type`, `reason`, `severity`

**Output (to DB):**
- Creates `ComplianceFlag` records for each violation (or none if all clear)
- Returns `violations_found` count + list of created flags

**LangGraph routing logic:**
- Router LLM auto-routes here if a tool just logged or edited an interaction
- Part of a multi-tool sequence: e.g., `[log_interaction → flag_compliance]`

**Form impact:**
- Compliance flags appear in "Flags" section on left panel
- Shows flag type, reason, severity
- If no violations, displays "No compliance issues"

---

## LangGraph Router

The core `router_node()` in `agent.py`:

1. **Reads the user message**
2. **Builds a context prompt** with available tools + current state (HCP, recent interaction, existing flags)
3. **Asks the LLM**: "Which tool(s) should I call, in what order?"
4. **LLM returns JSON**: `{"tools_to_call": [{"tool": "log_interaction"}, {"tool": "flag_compliance"}]}`
5. **Issues a `Command`** to LangGraph: execute these tools in sequence
6. **Each tool node** captures results → **final_node** compiles them into a user-facing message

### Why not hardcoded routing?
- If we hardcoded "if 'called' in message → log_interaction", we'd miss nuance (typos, sarcasm, indirect statements)
- LLM understands intent, contextual keywords, grammar
- Tool decisions are **LLM-driven**, satisfying the spec's requirement

---

## API Endpoints

### `POST /chat`
**Request:**
```json
{
  "hcp_id": 1,
  "message": "I just called Dr. Smith and discussed our new formulation. We also provided 2 sample kits."
}
```

**Response:**
```json
{
  "agent_message": "Logged interaction with Dr. Smith | Compliance check complete: 0 flags",
  "form_state": {
    "hcp": { "id": 1, "name": "Dr. Smith", ... },
    "current_interaction": {
      "id": 42,
      "interaction_type": "call",
      "sentiment": "neutral",
      "key_discussion_points": "Discussed new formulation, provided samples",
      "materials_shared": [],
      "samples_provided": [{"name": "sample kit", "qty": 2}]
    },
    "compliance_flags": [],
    "follow_ups": [...]
  }
}
```

### `GET /hcp/{hcp_id}`
Fetch current form state for a specific HCP (no message processing).

### `POST /hcp`
Create a new HCP record.

### `GET /health`
Health check.

---

## Database Schema

```
HCP
├── id (PK)
├── name
├── specialty
├── license_number (unique)
├── license_status (active, inactive, expired)
├── organization
├── email, phone
└── created_at, updated_at

Interaction (fk: hcp_id)
├── id (PK)
├── hcp_id (FK)
├── interaction_type (call, email, meeting, etc.)
├── date
├── sentiment (positive, neutral, negative)
├── key_discussion_points (text)
├── materials_shared (JSON list)
├── samples_provided (JSON list)
├── raw_notes (original chat message)
└── created_at, updated_at

ComplianceFlag (fk: hcp_id, interaction_id)
├── id (PK)
├── hcp_id (FK, optional)
├── interaction_id (FK)
├── flag_type (off_label, sample_limit_exceeded, etc.)
├── reason (text)
├── severity (info, warning, critical)
├── resolved (boolean)
└── created_at

FollowUp (fk: hcp_id, interaction_id)
├── id (PK)
├── hcp_id (FK)
├── interaction_id (FK, optional)
├── action (text)
├── due_date (datetime)
├── status (pending, completed, cancelled)
└── created_at
```

---

## Setup & Run

### Prerequisites
- Python 3.10+
- PostgreSQL (Neon or local)
- Anthropic API key

### Install
```bash
cd backend
pip install -r requirements.txt
```

### Environment
```bash
# .env or export
DATABASE_URL="postgresql://user:password@localhost/hcp_crm"
ANTHROPIC_API_KEY="sk-ant-..."
```

### Run
```bash
python -m uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

---

## Testing the Agent

### Example Flow
1. **Chat message**: "I just called Dr. Emily Johnson and discussed our diabetes treatment research. We gave her 3 sample packs of our new formulation."
   - **Router LLM** → detects `log_interaction` (new discussion)
   - **Tool**: extracts HCP name, type (call), sentiment (neutral), materials (diabetes treatment research), samples (3 packs)
   - **Tool**: creates Interaction record
   - **Router LLM** → also routes to `flag_compliance` (auto-check after logging)
   - **Tool**: checks samples (3 ≤ 5 max) + keywords → no violations
   - **Form update**: left panel shows new interaction + "No compliance issues"

2. **Correction**: "Wait, I meant we gave 5 samples, not 3."
   - **Router LLM** → detects `edit_interaction` (correction keyword "Wait")
   - **Tool**: diffs message, identifies `samples_provided` changed from [3] to [5]
   - **Tool**: updates DB, leaves other fields untouched
   - **Form update**: sample count updates to 5

3. **Context query**: "What did we discuss with Dr. Johnson before this?"
   - **Router LLM** → detects `search_interaction_history` (query keyword "discuss before")
   - **Tool**: fetches last 5 interactions, LLM summarizes
   - **Chat message**: "Previous discussions with Dr. Johnson focused on..." (briefing text)
   - **Form**: unchanged (this is read-only context)

4. **Follow-up**: "I'll send her the clinical trial protocol next week."
   - **Router LLM** → detects `schedule_follow_up` (commitment + timeframe)
   - **Tool**: extracts action ("send clinical trial protocol"), due_date (+7 days)
   - **Tool**: creates FollowUp record
   - **Form update**: new follow-up appears in "Pending Follow-ups"

---

## Key Design Points

1. **No hardcoded field mapping**: Every tool uses LLM to understand what changed, what to extract, what to flag.
2. **Router is LLM-driven**: Not a state machine or regex rules. Claude decides which tools to invoke.
3. **Read-only form**: Form state is a pure reflection of DB state mutated only by the agent. User cannot directly edit.
4. **Lean prototype**: No advanced features like multi-turn state persistence, session management, or complex validation—just the core agent workflow.
