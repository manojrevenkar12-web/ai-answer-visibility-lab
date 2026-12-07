import os
import warnings

import pytest

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
warnings.filterwarnings("ignore")


@pytest.fixture(scope="session")
def world():
    from aavl.world.sim import World

    return World(7)
