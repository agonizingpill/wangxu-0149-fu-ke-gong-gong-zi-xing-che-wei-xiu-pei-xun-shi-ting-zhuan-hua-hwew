"""试听与报名盖戳的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class TrialAttendanceTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-attendance-record', {'code': 'ATT-01', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-attendance-record', {'code': 'ATT-01'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'ATT-01', 'impression': 'IMP-01', 'course': 'WHEEL-1', 'learner': 'A-311', 'walkin_at': 636, 'signed_at': 658, 'event_tag': 'W-BOOK-9', 'state': 'signed'}
        payload['code'] = ' bad / internal '
        self.rejected('register-attendance-record', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-attendance-record')['items']), 3)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-attendance-record', {'code': 'ATT-01', 'impression': 'IMP-01', 'course': 'WHEEL-1', 'learner': 'A-311', 'walkin_at': 636, 'signed_at': 658, 'event_tag': 'W-BOOK-9', 'state': 'signed'}, 'duplicate_code')
        history = self.call('revisions-attendance-record', {'code': 'ATT-01'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'ATT-01')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-attendance-record', {'code': 'ATT-01', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-attendance-record', {'code': 'ATT-01'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-attendance-record', {'code': 'ATT-01', 'if_revision': 1})
        self.assertNotIn('ATT-01', [row['code'] for row in self.call('browse-attendance-record')['items']])
        changes = self.call('revisions-attendance-record', {'code': 'ATT-01'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-attendance-record', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-attendance-record', {'impression': 'IMP-01'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'ATT-01' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-attendance-record', {'code': 'ATT-01', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-attendance-record', {'code': 'ATT-01'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-attendance-record', {'code': 'ATT-01', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-attendance-record', {'code': 'ATT-01'})['revisions']), 1)

    def test_same_learner_signed_after_trial(self):
        result = self.call('attribute-trial-enrollment', {'channel': 'CH-L', 'at': 800, 'lag': 60})
        self.assertEqual(result['enrollments'], 1)
        self.assertEqual(result['pairs'], {'IMP-01': 'ATT-01'})

    def test_later_foreign_name_does_not_steal_label(self):
        result = self.call('attribute-trial-enrollment', {'channel': 'CH-L', 'at': 800, 'lag': 60})
        self.assertEqual(result['excluded'], {'ATT-DUP': 'duplicate_enrollment', 'ATT-WRONG': 'learner_mismatch'})
