"""Paired performance benchmark analyzer with statistical and claim-boundary guards."""

__all__ = ["analyze_run", "format_report", "load_and_analyze", "percentile"]


def __getattr__(name: str):
    if name in __all__:
        from perf_analyzer import analyzer

        return getattr(analyzer, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
