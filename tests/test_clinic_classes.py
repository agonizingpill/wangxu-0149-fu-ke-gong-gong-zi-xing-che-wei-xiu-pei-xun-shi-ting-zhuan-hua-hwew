"""公开维修课堂档位的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class ClinicClassesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-clinic-class', {'code': 'WHEEL-1', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-clinic-class', {'code': 'WHEEL-1'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'WHEEL-1', 'skill': 'wheel', 'level': 1, 'starts': 920, 'cutoff': 860, 'capacity': 8, 'reserved': 4, 'room': '轮缘教学室'}
        payload['code'] = ' bad / internal '
        self.rejected('register-clinic-class', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-clinic-class')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-clinic-class', {'code': 'WHEEL-1', 'skill': 'wheel', 'level': 1, 'starts': 920, 'cutoff': 860, 'capacity': 8, 'reserved': 4, 'room': '轮缘教学室'}, 'duplicate_code')
        history = self.call('revisions-clinic-class', {'code': 'WHEEL-1'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'WHEEL-1')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-clinic-class', {'code': 'WHEEL-1', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-clinic-class', {'code': 'WHEEL-1'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-clinic-class', {'code': 'WHEEL-1', 'if_revision': 1})
        self.assertNotIn('WHEEL-1', [row['code'] for row in self.call('browse-clinic-class')['items']])
        changes = self.call('revisions-clinic-class', {'code': 'WHEEL-1'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-clinic-class', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-clinic-class', {'skill': 'wheel'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'WHEEL-1' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-clinic-class', {'code': 'WHEEL-1', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-clinic-class', {'code': 'WHEEL-1'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-clinic-class', {'code': 'WHEEL-1', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-clinic-class', {'code': 'WHEEL-1'})['revisions']), 1)

    def test_reserved_seat_holds_capacity(self):
        result = self.call('class-admission-window', {'code': 'WHEEL-1', 'at': 800})
        self.assertEqual(result['remaining'], 4)

    def test_event_time_equal_cutoff_closes(self):
        result = self.call('class-admission-window', {'code': 'WHEEL-1', 'at': 860})
        self.assertEqual(result['status'], 'registration_closed')
