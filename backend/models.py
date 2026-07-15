"""
SQLAlchemy ORM models for HCP engagement CRM.
"""
from datetime import datetime
from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class HCP(Base):
    """Healthcare Provider profile."""
    __tablename__ = "hcp"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, index=True)
    specialty = Column(String(255))
    license_number = Column(String(255), unique=True)
    license_status = Column(String(50), default="active")  # active, inactive, expired
    organization = Column(String(255))
    email = Column(String(255))
    phone = Column(String(20))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    interactions = relationship("Interaction", back_populates="hcp", cascade="all, delete-orphan")
    compliance_flags = relationship("ComplianceFlag", back_populates="hcp", cascade="all, delete-orphan")
    follow_ups = relationship("FollowUp", back_populates="hcp", cascade="all, delete-orphan")


class Interaction(Base):
    """Logged interaction with an HCP."""
    __tablename__ = "interaction"
    
    id = Column(Integer, primary_key=True)
    hcp_id = Column(Integer, ForeignKey("hcp.id"), nullable=False, index=True)
    interaction_type = Column(String(50), default="call")  # call, email, meeting, etc.
    date = Column(DateTime, default=datetime.utcnow, index=True)
    sentiment = Column(String(20), default="neutral")  # positive, neutral, negative
    key_discussion_points = Column(Text)  # structured summary (LLM-extracted)
    materials_shared = Column(JSON)  # list of material names/types
    samples_provided = Column(JSON)  # list of sample info (name, qty, etc.)
    raw_notes = Column(Text)  # original chat message from rep
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    hcp = relationship("HCP", back_populates="interactions")
    compliance_flags = relationship("ComplianceFlag", back_populates="interaction", cascade="all, delete-orphan")
    follow_ups = relationship("FollowUp", back_populates="interaction")


class ComplianceFlag(Base):
    """Compliance alert attached to an interaction or HCP."""
    __tablename__ = "compliance_flag"
    
    id = Column(Integer, primary_key=True)
    hcp_id = Column(Integer, ForeignKey("hcp.id"), index=True)
    interaction_id = Column(Integer, ForeignKey("interaction.id"), index=True)
    flag_type = Column(String(100), nullable=False)  # off_label, sample_limit_exceeded, etc.
    reason = Column(Text, nullable=False)
    severity = Column(String(20), default="warning")  # info, warning, critical
    resolved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    hcp = relationship("HCP", back_populates="compliance_flags")
    interaction = relationship("Interaction", back_populates="compliance_flags")


class FollowUp(Base):
    """Task/follow-up scheduled from an interaction."""
    __tablename__ = "follow_up"
    
    id = Column(Integer, primary_key=True)
    hcp_id = Column(Integer, ForeignKey("hcp.id"), nullable=False, index=True)
    interaction_id = Column(Integer, ForeignKey("interaction.id"))
    action = Column(String(255), nullable=False)
    due_date = Column(DateTime, nullable=False, index=True)
    status = Column(String(20), default="pending")  # pending, completed, cancelled
    created_at = Column(DateTime, default=datetime.utcnow)
    
    hcp = relationship("HCP", back_populates="follow_ups")
    interaction = relationship("Interaction", back_populates="follow_ups")
