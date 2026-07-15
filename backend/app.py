"""
FastAPI server: chat endpoint, form state sync, HCP management.
"""
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
import uuid

from db import get_db, init_db, SessionLocal
from models import HCP, Interaction, ComplianceFlag, FollowUp
from schemas import ChatRequest, ChatMessage, FormState, HCPCreate, HCPResponse
from agent import process_chat_message
from config import HOST, PORT

# Initialize DB on startup
init_db()

app = FastAPI(title="HCP CRM Agent")

# CORS — must be added before any routes
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def serialize_hcp(hcp) -> dict:
    if not hcp:
        return None
    return {
        "id": hcp.id,
        "name": hcp.name,
        "specialty": hcp.specialty,
        "license_number": hcp.license_number,
        "license_status": hcp.license_status,
        "organization": hcp.organization,
        "email": hcp.email,
        "phone": hcp.phone,
        "created_at": hcp.created_at.isoformat() if hcp.created_at else None,
        "updated_at": hcp.updated_at.isoformat() if hcp.updated_at else None,
    }


def serialize_interaction(i) -> dict:
    if not i:
        return None
    return {
        "id": i.id,
        "hcp_id": i.hcp_id,
        "interaction_type": i.interaction_type,
        "sentiment": i.sentiment,
        "key_discussion_points": i.key_discussion_points,
        "materials_shared": i.materials_shared or [],
        "samples_provided": i.samples_provided or [],
        "raw_notes": i.raw_notes,
        "date": i.date.isoformat() if i.date else None,
        "created_at": i.created_at.isoformat() if i.created_at else None,
        "updated_at": i.updated_at.isoformat() if i.updated_at else None,
    }


def serialize_flag(f) -> dict:
    if not f:
        return None
    return {
        "id": f.id,
        "hcp_id": f.hcp_id,
        "interaction_id": f.interaction_id,
        "flag_type": f.flag_type,
        "reason": f.reason,
        "severity": f.severity,
        "resolved": f.resolved,
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


def serialize_followup(fu) -> dict:
    if not fu:
        return None
    return {
        "id": fu.id,
        "hcp_id": fu.hcp_id,
        "interaction_id": fu.interaction_id,
        "action": fu.action,
        "due_date": fu.due_date.isoformat() if fu.due_date else None,
        "status": fu.status,
        "created_at": fu.created_at.isoformat() if fu.created_at else None,
    }


# ============================================================================
# Endpoints
# ============================================================================

@app.post("/chat")
async def chat(req: ChatRequest, db: Session = Depends(get_db)) -> dict:
    """
    Process a user message through the LangGraph agent.
    Returns: agent response + updated form state.
    """
    hcp = db.query(HCP).filter(HCP.id == req.hcp_id).first()
    if not hcp:
        raise HTTPException(status_code=404, detail="HCP not found")

    result = process_chat_message(req.hcp_id, req.message, db)
    fs = result["form_state"]

    return {
        "agent_message": result["agent_message"],
        "tools_executed": result.get("tools_executed", []),
        "form_state": {
            "hcp": serialize_hcp(fs.get("hcp")),
            "current_interaction": serialize_interaction(fs.get("current_interaction")),
            "compliance_flags": [serialize_flag(f) for f in (fs.get("compliance_flags") or [])],
            "follow_ups": [serialize_followup(fu) for fu in (fs.get("follow_ups") or [])],
        },
        "tool_results": result["tool_results"],
    }


@app.get("/hcp/{hcp_id}")
async def get_hcp(hcp_id: int, db: Session = Depends(get_db)) -> dict:
    """Get HCP profile and current form state."""
    hcp = db.query(HCP).filter(HCP.id == hcp_id).first()
    if not hcp:
        raise HTTPException(status_code=404, detail="HCP not found")

    current_interaction = (
        db.query(Interaction)
        .filter(Interaction.hcp_id == hcp_id)
        .order_by(Interaction.date.desc())
        .first()
    )

    flags = db.query(ComplianceFlag).filter(
        ComplianceFlag.hcp_id == hcp_id,
        ComplianceFlag.resolved == False,
    ).all()

    follow_ups = db.query(FollowUp).filter(
        FollowUp.hcp_id == hcp_id,
        FollowUp.status == "pending",
    ).all()

    return {
        "hcp": serialize_hcp(hcp),
        "current_interaction": serialize_interaction(current_interaction),
        "compliance_flags": [serialize_flag(f) for f in flags],
        "follow_ups": [serialize_followup(fu) for fu in follow_ups],
    }


@app.get("/hcp")
async def list_hcps(db: Session = Depends(get_db)) -> list:
    """List all HCPs."""
    hcps = db.query(HCP).order_by(HCP.id).all()
    return [serialize_hcp(h) for h in hcps]


@app.post("/hcp")
async def create_hcp(hcp: HCPCreate, db: Session = Depends(get_db)) -> dict:
    """Create a new HCP."""
    if hcp.license_number:
        existing = db.query(HCP).filter(HCP.license_number == hcp.license_number).first()
        if existing:
            raise HTTPException(status_code=400, detail="License number already exists")

    new_hcp = HCP(**hcp.dict())
    db.add(new_hcp)
    db.commit()
    db.refresh(new_hcp)
    return serialize_hcp(new_hcp)


@app.get("/health")
async def health() -> dict:
    """Health check."""
    return {"status": "ok"}


# ============================================================================
# Run
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)
