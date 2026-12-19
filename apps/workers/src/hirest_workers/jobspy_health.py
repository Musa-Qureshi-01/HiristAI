"""Import-only check for the packaged JobSpy dependency."""


def validate_jobspy_package() -> None:
    try:
        from jobspy import scrape_jobs

        if not callable(scrape_jobs):
            raise TypeError("JobSpy entrypoint is not callable.")
    except (ImportError, OSError, RuntimeError, TypeError, ValueError):
        raise RuntimeError("JobSpy pilot unavailable: check the worker package.") from None
