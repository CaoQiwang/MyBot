from __future__ import annotations

from typing import Any


# 默认可压缩工具列表：输出较长、且历史值不再重要的工具
DEFAULT_COMPRESSIBLE_TOOLS: set[str] = {
    "read_file",
    "list_dir",
    "write_file",
    "arxiv",
    "exec",
    "web_search",
    "web_fetch",
    "pdf_read",
    "github_repo",
}

CLEARED_PLACEHOLDER = "Old tool result content cleared"


class MicroCompact:
    """微压缩：将早期轮次中可压缩工具的 tool result 替换为占位符，以节省上下文窗口。

    触发条件（同时满足）：
      1. 该 tool message 不在最近 N 轮（round）内；
      2. 该 tool 的 name 在 compressible_tools 列表中。

    一轮（round）的定义：一条 user 消息及其后续所有 assistant / tool 消息，
    直到下一条 user 消息为止。
    """

    def __init__(
        self,
        recent_rounds: int = 2,
        compressible_tools: set[str] | None = None,
    ):
        self.recent_rounds = recent_rounds
        self.compressible_tools = (
            compressible_tools if compressible_tools is not None
            else DEFAULT_COMPRESSIBLE_TOOLS
        )

    # ------------------------------------------------------------------
    # public
    # ------------------------------------------------------------------

    def compact(self, messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
        """返回压缩后的消息列表和本次清理的消息数。

        Returns:
            (compacted_messages, cleared_count)
        """
        protected_start = self._find_protected_start(messages)

        result: list[dict[str, Any]] = []
        cleared_count = 0
        for idx, msg in enumerate(messages):
            if (
                idx < protected_start
                and msg.get("role") == "tool"
                and msg.get("name") in self.compressible_tools
                and msg.get("content") != CLEARED_PLACEHOLDER
            ):
                result.append({**msg, "content": CLEARED_PLACEHOLDER})
                cleared_count += 1
            else:
                result.append(msg)
        return result, cleared_count

    # ------------------------------------------------------------------
    # internal
    # ------------------------------------------------------------------

    def _find_protected_start(self, messages: list[dict[str, Any]]) -> int:
        """找到受保护区域的起始索引（最近 N 轮的第一条 user 消息位置）。

        从后向前扫描，遇到 ``recent_rounds`` 条 user 消息后，
        该 user 消息的索引即为受保护区域起点。
        """
        user_count = 0
        for i in range(len(messages) - 1, -1, -1):
            if messages[i].get("role") == "user":
                user_count += 1
                if user_count >= self.recent_rounds:
                    return i
        # 总轮次不足 N 轮，全部保护
        return 0