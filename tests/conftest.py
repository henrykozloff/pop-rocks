import os
import tempfile

# Saved sites go to a throwaway folder, never the person's own list
os.environ["POP_ROCKS_HOME"] = tempfile.mkdtemp()

import pytest

from poprocks.engine import Engine


@pytest.fixture(scope="session")
def engine():
    return Engine()


@pytest.fixture
def grid():
    """A made up spot: a strong substation two miles away and plenty of power plants."""
    return {
        "subs": {
            "any": {"mi": 1.0, "kv": 69},
            "60": {"mi": 1.0, "kv": 69},
            "100": {"mi": 2.0, "kv": 138},
            "220": {"mi": 1.8, "kv": 230},
            "345": {"mi": 12.0, "kv": 345},
        },
        "line220": {"mi": 1.5, "kv": 230},
        "line345": {"mi": 11.0, "kv": 345},
        "gen_mw": 2400,
        "spare": None,
        "second": {},
    }
