from collections import Counter
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]
CONFIG = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_live_retry_policy(pytester):
    probe = pytester.makepyfile("""
        from collections import Counter
        from pathlib import Path

        import duckdb
        import pytest

        attempts = Counter()

        @pytest.mark.live
        @pytest.mark.parametrize("case", [
            "transient", "persistent", "not_found", "other_host", "assertion", "then_assert",
            "head_timeout", "get_timeout", "persistent_timeout", "other_host_timeout",
            "non_parquet_timeout", "other_io_error", "timeout_assertion", "timeout_then_assert",
        ])
        def test_read(case):
            attempts[case] += 1
            with Path("attempts.txt").open("a") as f:
                print(case, file=f)
            if case in ("transient", "head_timeout", "get_timeout") and attempts[case] == 2:
                return
            if case in ("then_assert", "timeout_then_assert") and attempts[case] == 2:
                raise AssertionError("vote totals differ on retry")
            host = "other.example" if case in ("other_host", "other_host_timeout") else "lake.electiondata.my"
            status = "404 Not Found" if case == "not_found" else "500 Internal Server Error"
            resource = "demo.csv" if case == "non_parquet_timeout" else "demo.parquet"
            url = f"https://{host}/results_saluran/{resource}"
            method = "GET" if case == "get_timeout" else "HEAD"
            try:
                if "timeout" in case:
                    raise duckdb.IOException(
                        f"IO Error: Timeout was reached error for HTTP {method} to '{url}'"
                    )
                if case == "other_io_error":
                    raise duckdb.IOException(f"IO Error: Permission denied reading '{url}'")
                raise duckdb.HTTPException(
                    f"HTTP Error: HTTP GET error on '{url}' (HTTP {status})"
                )
            except (duckdb.HTTPException, duckdb.IOException):
                if case in ("assertion", "timeout_assertion"):
                    raise AssertionError("vote totals differ")
                raise


        @pytest.fixture
        def broken_setup():
            with Path("attempts.txt").open("a") as f:
                print("setup", file=f)
            raise RuntimeError("invalid schema")

        @pytest.mark.live
        def test_setup(broken_setup):
            pass
    """)
    result = pytester.runpytest_subprocess(
        "-c", str(CONFIG), "-q", "-m", "live", "--reruns", "1", str(probe)
    )
    result.assert_outcomes(passed=3, failed=11, errors=1)
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    assert Counter((pytester.path / "attempts.txt").read_text().splitlines()) == {
        "transient": 2, "persistent": 2, "not_found": 1, "other_host": 1,
        "assertion": 1, "then_assert": 2, "setup": 1,
        "head_timeout": 2, "get_timeout": 2, "persistent_timeout": 2,
        "other_host_timeout": 1, "non_parquet_timeout": 1, "other_io_error": 1,
        "timeout_assertion": 1, "timeout_then_assert": 2,
    }
