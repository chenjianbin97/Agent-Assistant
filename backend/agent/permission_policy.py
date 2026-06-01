"""PermissionPolicy - tool-level access control."""


class PermissionPolicy:
    """工具级权限控制。deny 优先于 allow。allow=None 表示不限制（除非在 deny 中）。"""

    def __init__(self, *, allow: set[str] | None = None, deny: set[str] | None = None):
        self._allow = allow
        self._deny = deny or set()

    def is_allowed(self, tool_name: str) -> bool:
        if tool_name in self._deny:
            return False
        if self._allow is None:
            return True
        return tool_name in self._allow

    @classmethod
    def allow_all(cls) -> "PermissionPolicy":
        return cls()

    @classmethod
    def whitelist(cls, *tool_names: str) -> "PermissionPolicy":
        return cls(allow=set(tool_names))

    @classmethod
    def blacklist(cls, *tool_names: str) -> "PermissionPolicy":
        return cls(deny=set(tool_names))
