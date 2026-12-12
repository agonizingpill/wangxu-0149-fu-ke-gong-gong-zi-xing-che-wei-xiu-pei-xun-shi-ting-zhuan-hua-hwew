"""试听渠道说明的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class TrialChannelsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-trial-channel', {'code': 'CH-L', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-trial-channel', {'code': 'CH-L'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'CH-L', 'course': 'WHEEL-1', 'surface': 'display', 'audience': 'adult', 'published': 600, 'pause_at': 850, 'version_note': '桌面轮缘试听课'}
        payload['code'] = ' bad / internal '
        self.rejected('register-trial-channel', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-trial-channel')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-trial-channel', {'code': 'CH-L', 'course': 'WHEEL-1', 'surface': 'display', 'audience': 'adult', 'published': 600, 'pause_at': 850, 'version_note': '桌面轮缘试听课'}, 'duplicate_code')
        history = self.call('revisions-trial-channel', {'code': 'CH-L'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'CH-L')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-trial-channel', {'code': 'CH-L', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-trial-channel', {'code': 'CH-L'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-trial-channel', {'code': 'CH-L', 'if_revision': 1})
        self.assertNotIn('CH-L', [row['code'] for row in self.call('browse-trial-channel')['items']])
        changes = self.call('revisions-trial-channel', {'code': 'CH-L'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-trial-channel', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-trial-channel', {'course': 'WHEEL-1'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'CH-L' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-trial-channel', {'code': 'CH-L', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-trial-channel', {'code': 'CH-L'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-trial-channel', {'code': 'CH-L', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-trial-channel', {'code': 'CH-L'})['revisions']), 1)

    def test_channel_excludes_history_prior_to_launch(self):
        result = self.call('trial-channel-status', {'code': 'CH-L', 'at': 580})
        self.assertEqual(result['status'], 'not_promotable')

    def test_current_channel_contains_class_revision(self):
        result = self.call('trial-channel-status', {'code': 'CH-L', 'at': 800})
        self.assertEqual(result['class_revision'], 1)
