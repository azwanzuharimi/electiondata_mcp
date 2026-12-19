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
        ])
        def test_read(case):
            attempts[case] += 1
            with Path("attempts.txt").open("a") as f:
                print(case, file=f)
            if case == "transient" and attempts[case] == 2:
                return
            if case == "then_assert" and attempts[case] == 2:
                raise AssertionError("vote totals differ on retry")
            host = "other.example" if case == "other_host" else "lake.electiondata.my"
            status = "404 Not Found" if case == "not_found" else "500 Internal Server Error"
            try:
                raise duckdb.HTTPException(
                    f"HTTP Error: HTTP GET error on 'https://{host}/results_saluran/demo.parquet' (HTTP {status})"
                )
            except duckdb.HTTPException:
                if case == "assertion":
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
    result.assert_outcomes(passed=1, failed=5, errors=1)
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    assert Counter((pytester.path / "attempts.txt").read_text().splitlines()) == {
        "transient": 2, "persistent": 2, "not_found": 1, "other_host": 1,
        "assertion": 1, "then_assert": 2, "setup": 1,
    }
