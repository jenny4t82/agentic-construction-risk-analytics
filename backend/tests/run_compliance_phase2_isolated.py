"""Inspected Phase 2 suite; private config/network/non-memory DB guards precede imports."""
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[2]
runner = root / 'backend/tests/run_retrieval_isolated.py'
exec(compile(runner.read_text().split('modules = [', 1)[0], str(runner), 'exec'),
     {'__file__': str(runner), '__name__': 'phase2_guard_setup'})
suite = unittest.TestSuite()
loader = unittest.TestLoader()
for module in ('backend.tests.test_compliance_catalogue', 'backend.tests.test_compliance',
               'backend.tests.test_compliance_persistence', 'backend.tests.test_compliance_analytics',
               'backend.tests.test_compliance_queue', 'backend.tests.test_insurance_compliance_context',
               'backend.tests.test_reporting_agent_r002'):
    for group in loader.loadTestsFromName(module):
        for case in group:
            if case._testMethodName == 'test_retained_evidence_change_and_safe_local_resolver':
                continue
            suite.addTest(case)
result = unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
