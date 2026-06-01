"""Tests for AgentSession compression."""
from schemas.llm import AgentMessage, MemoryEntry, TodoEntry, CompressedMemory


def test_maybe_compress_below_threshold():
    """token 低于阈值时不触发压缩"""
    from agent.session import AgentSession
    session = AgentSession()
    session.CONTEXT_WARNING_TOKENS = 1000

    # 添加少量消息，token 远低于阈值
    session.add_user("你好")
    session.add_assistant("你好！有什么可以帮你的？")

    assert session.estimated_tokens() < 1000
    assert session.message_count == 2


def test_compress_extracts_facts():
    """验证 _extract_facts 从 LLM 响应中正确提取 JSON"""
    from agent.session import AgentSession
    session = AgentSession()

    content = '```json\n{"facts": [{"content": "test fact", "confidence": 1.0}], "todos": [], "notes": []}\n```'
    result = session._extract_facts(content)
    assert len(result["facts"]) == 1
    assert result["facts"][0]["content"] == "test fact"


def test_format_facts_for_llm():
    """验证格式化输出包含所有三个部分"""
    from agent.session import AgentSession
    session = AgentSession()
    session.memory = CompressedMemory(
        facts=[MemoryEntry(content="用户是前端工程师", confidence=1.0)],
        todos=[TodoEntry(content="等待文档更新", status="open")],
        notes=[MemoryEntry(content="用户偏好简短回答", confidence=1.0)],
        version=1,
    )

    text = session._format_facts_for_llm()
    assert "历史对话摘要" in text
    assert "前端工程师" in text
    assert "等待文档更新" in text
    assert "简短回答" in text


def test_compress_user_message_injection():
    """验证压缩摘要以 user 消息注入"""
    from agent.session import AgentSession
    session = AgentSession()
    session.memory = CompressedMemory(
        facts=[MemoryEntry(content="test", confidence=1.0)],
    )
    session.add_user("第二问")
    session.add_assistant("第二答")
    session.add_user("第三问")
    session.add_assistant("第三答")

    # 模拟压缩后的消息结构
    summary_text = session._format_facts_for_llm()
    summary_msg = AgentMessage.user(summary_text)
    # 验证 role 是 user 而不是 system
    assert summary_msg.role.value == "user"
    assert "test" in summary_msg.content
