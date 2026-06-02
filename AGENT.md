# 项目 Agent 指令

- Python 3.12+。
- 包管理使用 `uv`。禁止使用 `pip`。
- 所有函数必须有类型注解和 Google 格式 docstring。
- 代码检查命令：`uv run ruff check . --fix`。
- 测试使用 pytest，测试位于 `tests/` 目录。
- 验证命令：`uv run pytest -x --tb=short`。
- 异步优先使用 `async`/`await`，避免阻塞调用。
- 日志使用 `loguru` 或 `structlog`。禁止使用 `print`。
