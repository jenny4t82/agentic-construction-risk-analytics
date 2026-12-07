"""Owner-scoped Insurance discovery using synthetic in-memory fixtures only."""
import unittest
from backend.tests import test_insurance_persistence as fixtures
from app.auth import get_current_user
from app.database import get_db
from app.db_models import UserAccount
from app.main import app


class InsuranceDiscoveryTests(unittest.TestCase):
    observation_id = fixtures.InsurancePersistenceApiTests.observation_id
    setUp = fixtures.InsurancePersistenceApiTests.setUp
    tearDown = fixtures.InsurancePersistenceApiTests.tearDown
    _draft_body = fixtures.InsurancePersistenceApiTests._draft_body
    _create_draft = fixtures.InsurancePersistenceApiTests._create_draft
    _counts = fixtures.InsurancePersistenceApiTests._counts

    def other_officer(self):
        officer = UserAccount(user_id="synthetic-other-officer", email="other@test.invalid", password_hash="unused", role="safety_officer", is_active=True)
        self.session.add(officer)
        self.session.commit()
        return officer

    def test_owner_listing_never_exposes_another_officers_draft(self):
        self._create_draft()
        other = self.other_officer()
        self.actor = other
        self.assertEqual(self.client.get('/insurance/incidents').json()['total'], 0)
        created = self.client.post('/insurance/incidents', json=self._draft_body(incident_id="OTHER-INC-1", idempotency_key="other-create-0001"))
        self.assertEqual(created.status_code, 201)
        self.assertEqual([row['incident_id'] for row in self.client.get('/insurance/incidents').json()['items']], ['OTHER-INC-1'])
        self.actor = self.officer
        self.assertEqual(self.client.get('/insurance/incidents').json()['total'], 1)

    def test_admin_can_discover_all_drafts(self):
        self._create_draft()
        self.actor = self.other_officer()
        self.client.post('/insurance/incidents', json=self._draft_body(incident_id="OTHER-INC-2", idempotency_key="other-create-0002"))
        admin = UserAccount(user_id="synthetic-admin", email="admin@test.invalid", password_hash="unused", role="admin", is_active=True)
        self.session.add(admin)
        self.session.commit()
        self.actor = admin
        self.assertEqual(self.client.get('/insurance/incidents').json()['total'], 2)

    def test_listing_is_paginated_filtered_and_read_only(self):
        self._create_draft()
        self.client.post('/insurance/incidents', json=self._draft_body(incident_id="SECOND-INC", idempotency_key="second-create-0001"))
        before = self._counts()
        first = self.client.get('/insurance/incidents?limit=1&offset=0').json()
        second = self.client.get('/insurance/incidents?limit=1&offset=1').json()
        self.assertEqual(first['total'], 2)
        self.assertNotEqual(first['items'][0]['incident_id'], second['items'][0]['incident_id'])
        self.assertEqual(self.client.get('/insurance/incidents?q=second').json()['total'], 1)
        self.assertEqual(self.client.get('/insurance/incidents', params={'observation_id': self.observation_id}).json()['total'], 2)
        self.assertEqual(self.client.get('/insurance/incidents?observation_id=missing').json()['total'], 0)
        self.assertEqual(self._counts(), before)

    def test_wildcards_are_literal_and_cannot_expand_discovery(self):
        self._create_draft()
        for query in ['%', '_', "' OR 1=1 --"]:
            self.assertEqual(self.client.get('/insurance/incidents', params={'q': query}).json()['total'], 0)

    def test_ordinary_and_unauthenticated_users_cannot_list(self):
        self.actor = self.regular
        self.assertEqual(self.client.get('/insurance/incidents').status_code, 403)
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get('/insurance/incidents').status_code, 401)

    def test_invalid_pagination_is_rejected(self):
        for query in ['limit=0', 'limit=101', 'offset=-1', 'limit=invalid']:
            self.assertEqual(self.client.get('/insurance/incidents?' + query).status_code, 422)

    def test_missing_database_returns_unavailable(self):
        app.dependency_overrides[get_db] = lambda: None
        self.assertEqual(self.client.get('/insurance/incidents').status_code, 503)

    def test_reopen_from_list_returns_exact_saved_revision_and_money(self):
        self._create_draft()
        item = self.client.get('/insurance/incidents').json()['items'][0]
        reopened = self.client.get('/insurance/incidents/' + item['incident_id']).json()
        self.assertEqual(reopened, item)
        self.assertEqual(reopened['financials']['medical_cost'], '125.10')
        self.assertEqual(reopened['draft_revision'], 1)


if __name__ == '__main__':
    unittest.main()
