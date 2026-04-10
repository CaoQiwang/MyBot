"""简单的记忆压缩模块集成测试。

模拟一段真实的多轮对话（文件操作、代码编写等），验证：
  1. 未达到最小轮次时不触发压缩
  2. 达到阈值后自动触发压缩
  3. 压缩结果能正确收集
  4. 间隔内不重复压缩，间隔后再次触发
  5. 第二次压缩时已有记忆会传给提取器

运行方式:
    python -m pytest mybot/tests/test_memory_compact_simple.py -v
    或
    python mybot/tests/test_memory_compact_simple.py
"""

from __future__ import annotations

import asyncio
import functools
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mybot.agent.context.sessionMemoryCompact import SessionMemoryCompact
from mybot.provider import OpenAIProvider


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def async_test(coro_func):
    @functools.wraps(coro_func)
    def wrapper(*args, **kwargs):
        asyncio.run(coro_func(*args, **kwargs))
    return wrapper


def _provider() -> OpenAIProvider:
    return OpenAIProvider(api_key="sk-test", default_model="test-model")


# ---------------------------------------------------------------------------
# 模拟真实对话历史：用户让 bot 帮忙做文件操作和写代码
# ---------------------------------------------------------------------------

CONVERSATION: list[dict[str, Any]] = [
    # ── 第 1 轮：用户让 bot 读取项目结构 ──
    {"role": "user", "content": "帮我看看当前项目根目录下有哪些文件和文件夹"},
    {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_1", "type": "function",
         "function": {"name": "list_dir", "arguments": "{\"path\": \".\"}"}}
    ]},
    {"role": "tool", "name": "list_dir",
     "content": "mybot/\ntests/\nrequirements.txt\nREADME.md\n.gitignore"},
    {"role": "assistant", "content": "项目根目录下有 mybot/ 源码目录、tests/ 测试目录，以及 requirements.txt 等配置文件。"},

    # ── 第 2 轮：用户让 bot 读取某个文件 ──
    {"role": "user", "content": "读一下 requirements.txt 的内容"},
    {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_2", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\": \"requirements.txt\"}"}}
    ]},
    {"role": "tool", "name": "read_file",
     "content": "openai>=1.0\njson-repair\nrich\nprompt_toolkit"},
    {"role": "assistant", "content": "requirements.txt 中包含 openai、json-repair、rich、prompt_toolkit 四个依赖。"},

    # ── 第 3 轮：用户让 bot 写一个工具函数 ──
    {"role": "user", "content": "帮我在 mybot/utils.py 里写一个函数 count_lines(path)，统计文件行数"},
    {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_3", "type": "function",
         "function": {"name": "write_file",
                       "arguments": "{\"path\": \"mybot/utils.py\", \"content\": \"def count_lines(path):\\n    with open(path) as f:\\n        return sum(1 for _ in f)\\n\"}"}}
    ]},
    {"role": "tool", "name": "write_file", "content": "File written successfully."},
    {"role": "assistant", "content": "已在 mybot/utils.py 中创建 count_lines 函数。"},

    # ── 第 4 轮：用户让 bot 修改该函数 ──
    {"role": "user", "content": "给 count_lines 加个参数 encoding='utf-8'，默认用 utf-8 打开"},
    {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_4", "type": "function",
         "function": {"name": "edit_file",
                       "arguments": "{\"path\": \"mybot/utils.py\", \"old\": \"def count_lines(path):\", \"new\": \"def count_lines(path, encoding='utf-8'):\"}"}}
    ]},
    {"role": "tool", "name": "edit_file", "content": "Edit applied successfully."},
    {"role": "assistant", "content": "已给 count_lines 增加 encoding 参数，默认值为 'utf-8'。"},

    # ── 第 5 轮：用户询问项目依赖问题 ──
    {"role": "user", "content": "我想加一个 httpx 依赖，帮我加到 requirements.txt 里"},
    {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_5", "type": "function",
         "function": {"name": "edit_file",
                       "arguments": "{\"path\": \"requirements.txt\", \"old\": \"prompt_toolkit\", \"new\": \"prompt_toolkit\\nhttpx>=0.27\"}"}}
    ]},
    {"role": "tool", "name": "edit_file", "content": "Edit applied successfully."},
    {"role": "assistant", "content": "已将 httpx>=0.27 添加到 requirements.txt 末尾。"},

    # ── 第 6 轮：用户让 bot 帮忙写测试 ──
    {"role": "user", "content": "帮 count_lines 写个简单的 pytest 测试"},
    {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_6", "type": "function",
         "function": {"name": "write_file",
                       "arguments": "{\"path\": \"tests/test_utils.py\", \"content\": \"from mybot.utils import count_lines\\nimport tempfile, os\\n\\ndef test_count_lines():\\n    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as f:\\n        f.write('a\\\\nb\\\\nc\\\\n')\\n        path = f.name\\n    assert count_lines(path) == 3\\n    os.unlink(path)\\n\"}"}}
    ]},
    {"role": "tool", "name": "write_file", "content": "File written successfully."},
    {"role": "assistant", "content": "已在 tests/test_utils.py 创建测试，验证 count_lines 返回正确行数。"},
]


# 第一次压缩后预期返回的摘要
MEMORY_V1 = """\
### User Profile
- 用户是一名 Python 开发者，正在维护 mybot 项目。

### Active Goals
- 为项目添加工具函数 count_lines 并编写测试。

### Key Decisions
- count_lines 使用 encoding='utf-8' 作为默认编码。
- 新增 httpx 依赖。

### Important Context
- 项目依赖：openai, json-repair, rich, prompt_toolkit, httpx。
- 项目结构：mybot/ 源码, tests/ 测试。

### Open Questions
- (无)
"""

# 第二次压缩后预期返回的摘要（内容有更新）
MEMORY_V2 = """\
### User Profile
- 用户是一名 Python 开发者，正在维护 mybot 项目。

### Active Goals
- 为项目添加工具函数并编写测试。
- 用户开始关注项目的测试覆盖率。

### Key Decisions
- count_lines 使用 encoding='utf-8' 作为默认编码。
- 新增 httpx 依赖。
- 测试使用 pytest 框架。

### Important Context
- 项目依赖：openai, json-repair, rich, prompt_toolkit, httpx。
- 项目结构：mybot/ 源码, tests/ 测试。
- 已有测试文件：tests/test_utils.py。

### Open Questions
- (无)
"""


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestMemoryCompactSimple:
    """用真实对话场景验证记忆压缩模块的基本工作流程。"""

    @async_test
    async def test_full_conversation_lifecycle(self):
        """模拟 6 轮对话，验证记忆压缩的完整生命周期。"""
        smc = SessionMemoryCompact(
            _provider(), Path("."), min_turns=3, extract_interval=3,
        )

        call_count = 0
        captured_prompts: list[str] = []

        async def fake_run(msg: str) -> str:
            nonlocal call_count
            call_count += 1
            captured_prompts.append(msg)
            return MEMORY_V1 if call_count == 1 else MEMORY_V2

        with patch.object(smc._agent, "run", side_effect=fake_run):
            history: list[dict[str, Any]] = []

            # ── 第 1 轮：不触发 ──
            history.extend(CONVERSATION[0:4])   # user + tool_call + tool + assistant
            assert smc.maybe_extract(history) is False
            mem, collected = smc.get_memory_block()
            assert mem == "" and not collected, "第 1 轮不应有记忆"

            # ── 第 2 轮：不触发 ──
            history.extend(CONVERSATION[4:8])
            assert smc.maybe_extract(history) is False

            # ── 第 3 轮：达到 min_turns=3，首次触发 ──
            history.extend(CONVERSATION[8:12])
            started = smc.maybe_extract(history)
            assert started is True, "第 3 轮应触发首次压缩"
            assert smc._task is not None
            await smc._task

            mem, collected = smc.get_memory_block()
            assert collected is True, "应收集到新记忆"
            assert "count_lines" in mem or "Python" in mem, f"记忆内容不符预期: {mem!r}"
            assert "httpx" in mem, "记忆应包含 httpx 依赖信息"
            print(f"[第一次压缩] 记忆长度={len(mem)} chars ✓")

            # ── 第 4 轮：间隔内不触发 ──
            history.extend(CONVERSATION[12:16])
            assert smc.maybe_extract(history) is False, "间隔内不应触发"

            # ── 第 5 轮：间隔内不触发 ──
            history.extend(CONVERSATION[16:20])
            assert smc.maybe_extract(history) is False, "间隔内不应触发"

            # ── 第 6 轮：间隔到达，再次触发 ──
            history.extend(CONVERSATION[20:24])
            started = smc.maybe_extract(history)
            assert started is True, "第 6 轮应触发第二次压缩"
            await smc._task

            mem2, collected2 = smc.get_memory_block()
            assert collected2 is True
            assert "pytest" in mem2 or "测试" in mem2, f"第二次记忆应包含测试信息: {mem2!r}"
            print(f"[第二次压缩] 记忆长度={len(mem2)} chars ✓")

        # ── 验证提取器收到的 prompt ──
        assert call_count == 2, f"应调用提取器 2 次，实际 {call_count} 次"
        # 第一次不应包含 existing_memory
        assert "<existing_memory>" not in captured_prompts[0]
        # 第二次应包含已有记忆
        assert "<existing_memory>" in captured_prompts[1]
        print("[提取器 prompt 验证] ✓")

    @async_test
    async def test_format_history_with_real_conversation(self):
        """验证 _format_history 能正确格式化包含 tool 调用的真实对话。"""
        text = SessionMemoryCompact._format_history(CONVERSATION)

        # 应包含所有 user 消息
        assert "[user] 帮我看看当前项目根目录下有哪些文件和文件夹" in text
        assert "[user] 读一下 requirements.txt 的内容" in text
        assert "[user] 帮 count_lines 写个简单的 pytest 测试" in text

        # 应包含 tool 结果
        assert "[tool:list_dir]" in text
        assert "[tool:read_file]" in text
        assert "[tool:write_file]" in text
        assert "[tool:edit_file]" in text

        # assistant 的纯 tool_call 消息（content=None）不应出现
        # 但有文字回复的 assistant 消息应出现
        assert "[assistant] 项目根目录下有" in text
        assert "[assistant] 已在 mybot/utils.py" in text

        user_lines = [l for l in text.split("\n") if l.startswith("[user]")]
        assert len(user_lines) == 6, f"应有 6 条 user 消息，实际 {len(user_lines)}"
        print(f"[格式化验证] 总行数={len(text.splitlines())} ✓")

    def test_no_extraction_with_only_tool_messages(self):
        """只有 tool 消息（没有 user 消息）时不应触发压缩。"""
        smc = SessionMemoryCompact(
            _provider(), Path("."), min_turns=1, extract_interval=1,
        )
        history = [
            {"role": "tool", "name": "read_file", "content": "some content"},
            {"role": "assistant", "content": "done"},
        ] * 5
        assert smc.maybe_extract(history) is False


# ---------------------------------------------------------------------------
# 直接运行
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("记忆压缩模块 - 简单集成测试")
    print("=" * 60)

    t = TestMemoryCompactSimple()

    print("\n▶ test_full_conversation_lifecycle")
    t.test_full_conversation_lifecycle()
    print("  PASSED ✓")

    print("\n▶ test_format_history_with_real_conversation")
    t.test_format_history_with_real_conversation()
    print("  PASSED ✓")

    print("\n▶ test_no_extraction_with_only_tool_messages")
    t.test_no_extraction_with_only_tool_messages()
    print("  PASSED ✓")

    print("\n" + "=" * 60)
    print("全部通过 ✓")
    print("=" * 60)
