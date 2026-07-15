"""Local target-speaker spatial audio pipeline."""

__all__ = ["run_pipeline", "verify_run"]


def __getattr__(name: str):
    if name == "run_pipeline":
        from .pipeline import run_pipeline

        return run_pipeline
    if name == "verify_run":
        from .verification import verify_run

        return verify_run
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
