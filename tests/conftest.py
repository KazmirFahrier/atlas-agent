"""Give every test run its own warehouse and output folder."""
import importlib.util
import os
import tempfile
from pathlib import Path

_TMP = tempfile.TemporaryDirectory(prefix="atlas-tests-")
# Set before the packages are imported, because they read these once.
os.environ["ATLAS_DB_PATH"] = str(Path(_TMP.name) / "warehouse.duckdb")
os.environ["ATLAS_OUT_DIR"] = str(Path(_TMP.name) / "out")
os.environ["ATLAS_SQL_TIMEOUT_S"] = "1"

_SEED = Path(__file__).resolve().parents[1] / "data" / "seed.py"
_spec = importlib.util.spec_from_file_location("seed", _SEED)
_seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_seed)
_seed.build()
