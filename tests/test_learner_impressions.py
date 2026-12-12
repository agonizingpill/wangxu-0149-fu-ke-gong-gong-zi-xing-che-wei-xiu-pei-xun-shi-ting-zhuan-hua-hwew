"""试听邀请匿名触点的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class LearnerImpressionsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-lesson-impression', {'code': 'IMP-01', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-lesson-impression', {'code': 'IMP-01'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'IMP-01', 'channel': 'CH-L', 'learner': 'A-311', 'seen': 620, 'detail_at': 627, 'group_key': 'session-W1', 'consent': 1, 'source_id': 'poster-01'}
        payload['code'] = ' bad / internal '
        self.rejected('register-lesson-impression', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-lesson-impression')['items']), 4)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-lesson-impression', {'code': 'IMP-01', 'channel': 'CH-L', 'learner': 'A-311', 'seen': 620, 'detail_at': 627, 'group_key': 'session-W1', 'consent': 1, 'source_id': 'poster-01'}, 'duplicate_code')
        history = self.call('revisions-lesson-impression', {'code': 'IMP-01'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'IMP-01')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-lesson-impression', {'code': 'IMP-01', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-lesson-impression', {'code': 'IMP-01'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-lesson-impression', {'code': 'IMP-01', 'if_revision': 1})
        self.assertNotIn('IMP-01', [row['code'] for row in self.call('browse-lesson-impression')['items']])
        changes = self.call('revisions-lesson-impression', {'code': 'IMP-01'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-lesson-impression', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-lesson-impression', {'channel': 'CH-L'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'IMP-01' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-lesson-impression', {'code': 'IMP-01', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-lesson-impression', {'code': 'IMP-01'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-lesson-impression', {'code': 'IMP-01', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-lesson-impression', {'code': 'IMP-01'})['revisions']), 1)

    def test_repeated_invite_and_bad_clock_do_not_inflate_denominator(self):
        result = self.call('mature-learning-impressions', {'channel': 'CH-L', 'at': 800, 'lag': 60})
        self.assertEqual(result['n'], 2)
        self.assertEqual(result['clicks'], 1)

    def test_detail_clock_window_not_mature_yet(self):
        result = self.call('mature-learning-impressions', {'channel': 'CH-L', 'at': 681, 'lag': 60})
        self.assertEqual(result['clicks'], 0)
