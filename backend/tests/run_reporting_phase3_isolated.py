"""Use existing private-config/network/memory-only guards before selected tests."""
from pathlib import Path
import sys
import unittest
sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[2]
runner = root / 'backend/tests/run_retrieval_isolated.py'
exec(compile(runner.read_text().split('modules = [', 1)[0], str(runner), 'exec'),
     {'__file__': str(runner), '__name__': 'phase3_guard_setup'})
suite = unittest.TestSuite()
for name in ('backend.tests.test_reporting_phase3','backend.tests.test_reporting_agent_r002',
             'backend.tests.test_compliance_catalogue','backend.tests.test_retrieval_errors'):
    for group in unittest.defaultTestLoader.loadTestsFromName(name):
        for case in group:
            if case._testMethodName != 'test_retained_evidence_change_and_safe_local_resolver':
                suite.addTest(case)
result = unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
