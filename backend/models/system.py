"""
System models.
"""
from sqlalchemy import Column, String, Text, Integer, Boolean, DateTime, ForeignKey, Float, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from core.database import Base


class ModelConfig(Base):
    """Model configuration model."""

    __tablename__ = "model_configs"

    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    provider = Column(String(50), nullable=False)  # openai, anthropic, local
    model_name = Column(String(100), nullable=False)
    model_type = Column(String(20), nullable=False)  # chat, embedding
    api_key = Column(String(500), nullable=True)
    base_url = Column(String(500), nullable=True)
    is_default = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    priority = Column(Integer, default=0)
    max_tokens = Column(Integer, default=4096)
    temperature = Column(Float, default=0.7)
    price_per_1k_input = Column(Float, default=0.0)
    price_per_1k_output = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    usage_stats = relationship("UsageStatistics", back_populates="model_config")

    def __repr__(self):
        return f"<ModelConfig {self.name}>"


class Tool(Base):
    """Tool model."""

    __tablename__ = "tools"

    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    schema = Column(JSON, nullable=False)  # JSON Schema for parameters
    endpoint = Column(String(500), nullable=True)
    auth_type = Column(String(50), nullable=True)  # none, api_key, oauth
    auth_config = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    priority = Column(Integer, default=0)
    timeout = Column(Integer, default=30)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<Tool {self.name}>"


class ToolCall(Base):
    """Tool call log model."""

    __tablename__ = "tool_calls"

    id = Column(String(36), primary_key=True)
    tool_id = Column(String(36), ForeignKey("tools.id", ondelete="SET NULL"), nullable=True)
    tool_name = Column(String(100), nullable=False)
    message_id = Column(String(36), ForeignKey("messages.id", ondelete="CASCADE"), nullable=True)
    parameters = Column(JSON, nullable=True)
    result = Column(Text, nullable=True)
    status = Column(String(20), default="success")  # success, error, timeout
    error_message = Column(Text, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<ToolCall {self.tool_name}>"


class AuditLog(Base):
    """Audit log model."""

    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(100), nullable=False)
    resource = Column(String(100), nullable=False)
    resource_id = Column(String(36), nullable=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<AuditLog {self.action}>"


class UsageStatistics(Base):
    """Usage statistics model."""

    __tablename__ = "usage_statistics"

    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    model_id = Column(String(36), ForeignKey("model_configs.id", ondelete="SET NULL"), nullable=True)
    date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    request_count = Column(Integer, default=0)
    total_cost = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", back_populates="usage_stats")
    model_config = relationship("ModelConfig", back_populates="usage_stats")

    def __repr__(self):
        return f"<UsageStatistics {self.date}>"
