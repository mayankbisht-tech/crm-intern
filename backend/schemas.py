"""
Pydantic schemas for request/response validation.
"""
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class HCPBase(BaseModel):
    name: str
    specialty: Optional[str] = None
    license_number: Optional[str] = None
    license_status: str = "active"
    organization: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None


class HCPCreate(HCPBase):
    pass


class HCPResponse(HCPBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class InteractionBase(BaseModel):
    hcp_id: int
    interaction_type: str = "call"
    sentiment: str = "neutral"
    key_discussion_points: Optional[str] = None
    materials_shared: Optional[List[str]] = None
    samples_provided: Optional[List[dict]] = None
    raw_notes: str


class InteractionCreate(InteractionBase):
    pass


class InteractionUpdate(BaseModel):
    interaction_type: Optional[str] = None
    sentiment: Optional[str] = None
    key_discussion_points: Optional[str] = None
    materials_shared: Optional[List[str]] = None
    samples_provided: Optional[List[dict]] = None


class InteractionResponse(InteractionBase):
    id: int
    date: datetime
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ComplianceFlagBase(BaseModel):
    flag_type: str
    reason: str
    severity: str = "warning"


class ComplianceFlagResponse(ComplianceFlagBase):
    id: int
    hcp_id: Optional[int] = None
    interaction_id: Optional[int] = None
    resolved: bool
    created_at: datetime

    class Config:
        from_attributes = True


class FollowUpBase(BaseModel):
    hcp_id: int
    action: str
    due_date: datetime
    status: str = "pending"


class FollowUpCreate(FollowUpBase):
    interaction_id: Optional[int] = None


class FollowUpResponse(FollowUpBase):
    id: int
    interaction_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatMessage(BaseModel):
    """Message from rep in chat."""
    role: str  # "user" or "assistant"
    content: str


class ChatRequest(BaseModel):
    """Request to process a chat message."""
    hcp_id: int
    message: str
    session_id: Optional[str] = None


class FormState(BaseModel):
    """Current state of the left-side form (read-only to user)."""
    hcp: Optional[HCPResponse] = None
    current_interaction: Optional[InteractionResponse] = None
    compliance_flags: List[ComplianceFlagResponse] = []
    follow_ups: List[FollowUpResponse] = []
