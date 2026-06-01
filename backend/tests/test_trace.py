"""Tests for AgentSession turn grouping."""
import json
import tempfile
from pathlib import Path
from services.agent.session import AgentSession


class TestGetTurns:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        AgentSession.SESSION_DIR = Path(self.tmpdir)

    def _write_jsonl(self, cid, messages):
        filepath = Path(self.tmpdir) / f"{cid}.jsonl"
        with open(filepath, "w", encoding="utf-8") as f:
            for msg in messages:
                f.write(json.dumps(msg, ensure_ascii=False) + "\n")

    def test_empty_session(self):
        session = AgentSession("empty-cid")
        turns = session.get_turns()
        assert turns == {"turns": [], "summary": None}

    def test_single_turn_no_tools(self):
        self._write_jsonl("cid1", [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi!", "model": "deepseek-chat",
             "tool_calls": [], "reasoning": None, "usage": {"total_tokens": 50}},
        ])
        session = AgentSession("cid1")
        data = session.get_turns()
        assert len(data["turns"]) == 1
        t = data["turns"][0]
        assert t["user_message"] == "Hello"
        assert len(t["interactions"]) == 1
        assert t["interactions"][0]["type"] == "assistant"
        assert t["interactions"][0]["content"] == "Hi!"
        assert t["stats"]["llm_calls"] == 1
        assert t["stats"]["tokens"] == 50

    def test_turn_with_tool_calls(self):
        self._write_jsonl("cid2", [
            {"role": "user", "content": "Search Python"},
            {"role": "assistant", "content": "", "model": "deepseek-chat",
             "tool_calls": [{"id": "c1", "name": "web_search",
              "arguments": {"q": "Python"}}],
             "reasoning": None, "usage": {"total_tokens": 100}},
            {"role": "tool", "content": '{"results": ["a","b"]}',
             "tool_call_id": "c1", "tool_name": "web_search", "is_error": False},
            {"role": "assistant", "content": "Found 2 results", "model": "deepseek-chat",
             "tool_calls": [], "reasoning": "need to summarize",
             "usage": {"total_tokens": 80}},
        ])
        session = AgentSession("cid2")
        data = session.get_turns()
        assert len(data["turns"]) == 1
        t = data["turns"][0]
        assert len(t["interactions"]) == 3
        i0 = t["interactions"][0]
        assert i0["type"] == "assistant"
        assert i0["round"] == 1
        assert len(i0["tool_calls"]) == 1
        assert i0["tool_calls"][0]["name"] == "web_search"
        i1 = t["interactions"][1]
        assert i1["type"] == "tool_result"
        assert i1["tool_name"] == "web_search"
        i2 = t["interactions"][2]
        assert i2["type"] == "assistant"
        assert i2["round"] == 2
        assert i2["reasoning"] == "need to summarize"
        assert t["stats"]["llm_calls"] == 2
        assert t["stats"]["tool_calls"] == 1
        assert t["stats"]["tokens"] == 180

    def test_multiple_turns(self):
        self._write_jsonl("cid3", [
            {"role": "user", "content": "Q1"},
            {"role": "assistant", "content": "A1", "model": "m", "tool_calls": [],
             "reasoning": None, "usage": {"total_tokens": 10}},
            {"role": "user", "content": "Q2"},
            {"role": "assistant", "content": "A2", "model": "m", "tool_calls": [],
             "reasoning": None, "usage": {"total_tokens": 20}},
        ])
        session = AgentSession("cid3")
        data = session.get_turns()
        assert len(data["turns"]) == 2
        assert data["turns"][0]["user_message"] == "Q1"
        assert data["turns"][1]["user_message"] == "Q2"

    def test_skips_leading_non_user(self):
        self._write_jsonl("cid4", [
            {"role": "system", "content": "compressed facts",
             "extra": {"_source": "compressed_facts"}},
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi!", "model": "m", "tool_calls": [],
             "reasoning": None, "usage": {"total_tokens": 10}},
        ])
        session = AgentSession("cid4")
        data = session.get_turns()
        assert len(data["turns"]) == 1
        assert data["turns"][0]["user_message"] == "Hello"

    def test_tool_error(self):
        self._write_jsonl("cid5", [
            {"role": "user", "content": "Error test"},
            {"role": "assistant", "content": "", "model": "m",
             "tool_calls": [{"id": "c1", "name": "bad_tool", "arguments": {}}],
             "reasoning": None, "usage": {"total_tokens": 10}},
            {"role": "tool", "content": "Connection refused",
             "tool_call_id": "c1", "tool_name": "bad_tool", "is_error": True},
            {"role": "assistant", "content": "Tool failed", "model": "m",
             "tool_calls": [], "reasoning": None, "usage": {"total_tokens": 15}},
        ])
        session = AgentSession("cid5")
        data = session.get_turns()
        t = data["turns"][0]
        i1 = t["interactions"][1]
        assert i1["is_error"] == True
        assert "失败" in i1["summary"]
