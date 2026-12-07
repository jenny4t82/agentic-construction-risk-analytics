"""Phase 1 runner: explicit memory fixtures, no private config or external network.

Run from repository root with the selected interpreter, -I -B.
Never invokes pytest discovery, startup, migrations or a PostgreSQL engine.
"""
import os
from pathlib import Path
import platform
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
platform.machine = lambda: "isolated-synthetic-platform"
from backend.tests.reporting_agent._safety import install_guards

stats = install_guards()
os.environ.pop("R002_ARTIFACT_DIR", None)
original_open = Path.open


def safe_open(path, *args, **kwargs):
    if path.name == ".env" or path.name.startswith(".env."):
        raise RuntimeError("Retrieval runner forbids private environment files")
    return original_open(path, *args, **kwargs)


Path.open = safe_open
# Also guard builtins/io opens used by loaders rather than pathlib.
def private_file_guard(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)):
        name = Path(os.fsdecode(args[0])).name
        if name == ".env" or name.startswith(".env."):
            raise RuntimeError("Retrieval runner forbids private environment files")


sys.addaudithook(private_file_guard)
modules = [
    "backend.tests.test_retrieval_errors",
    "backend.tests.test_insurance_analytics",
    "backend.tests.test_insurance_discovery",
    "backend.tests.test_insurance_history_pagination",
    "backend.tests.test_reporting_agent_r002",
]
suite = unittest.TestSuite()
loader = unittest.TestLoader()
for module in modules:
    loaded = loader.loadTestsFromName(module)
    # This older case writes image assets; exclude rather than touch evidence.
    for group in loaded:
        if isinstance(group, unittest.TestSuite):
            for case in group:
                if case._testMethodName == "test_retained_evidence_change_and_safe_local_resolver":
                    continue
                suite.addTest(case)
        else:
            suite.addTest(group)
result = unittest.TextTestRunner(verbosity=1).run(suite)
print("SAFETY_COUNTS", stats)
sys.exit(0 if result.wasSuccessful() else 1)
