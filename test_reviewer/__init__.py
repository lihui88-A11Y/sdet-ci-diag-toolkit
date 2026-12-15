"""AST-based static reviewer for AI-generated Python test suites."""

__all__ = ["Finding", "ReviewReport", "format_report", "review_path", "review_source"]


def __getattr__(name: str):
    if name in __all__:
        from test_reviewer import reviewer

        return getattr(reviewer, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
