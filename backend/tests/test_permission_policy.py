"""Tests for PermissionPolicy."""
import pytest
from services.agent.permission_policy import PermissionPolicy


class TestPermissionPolicy:
    def test_allow_all_default(self):
        policy = PermissionPolicy()
        assert policy.is_allowed("any_tool")
        assert policy.is_allowed("rag_retrieve")

    def test_whitelist_allows_listed_tool(self):
        policy = PermissionPolicy(allow={"rag_retrieve", "web_search"})
        assert policy.is_allowed("rag_retrieve")
        assert policy.is_allowed("web_search")
        assert not policy.is_allowed("crawl_url")

    def test_blacklist_denies_listed_tool(self):
        policy = PermissionPolicy(deny={"dangerous_tool"})
        assert policy.is_allowed("safe_tool")
        assert not policy.is_allowed("dangerous_tool")

    def test_deny_takes_priority_over_allow(self):
        policy = PermissionPolicy(allow={"tool_a", "tool_b"}, deny={"tool_b"})
        assert policy.is_allowed("tool_a")
        assert not policy.is_allowed("tool_b")

    def test_allow_none_means_all_except_deny(self):
        policy = PermissionPolicy(deny={"blocked"})
        assert policy.is_allowed("anything")
        assert not policy.is_allowed("blocked")

    def test_whitelist_empty_denies_all(self):
        policy = PermissionPolicy(allow=set())
        assert not policy.is_allowed("any_tool")

    def test_allow_all_classmethod(self):
        policy = PermissionPolicy.allow_all()
        assert policy.is_allowed("anything")
        assert policy.is_allowed("anything_else")

    def test_whitelist_classmethod(self):
        policy = PermissionPolicy.whitelist("a", "b")
        assert policy.is_allowed("a")
        assert policy.is_allowed("b")
        assert not policy.is_allowed("c")

    def test_blacklist_classmethod(self):
        policy = PermissionPolicy.blacklist("x", "y")
        assert policy.is_allowed("z")
        assert not policy.is_allowed("x")
        assert not policy.is_allowed("y")
