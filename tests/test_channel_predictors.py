"""试听建议模型版本的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class ChannelPredictorsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-channel-policy', {'code': 'MODEL-C', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-channel-policy', {'code': 'MODEL-C'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'MODEL-C', 'skill': 'wheel', 'minimum_n': 2, 'click_alpha': 1, 'click_beta': 2, 'enroll_alpha': 1, 'enroll_beta': 2, 'window': 60, 'owner': '公开学习组'}
        payload['code'] = ' bad / internal '
        self.rejected('register-channel-policy', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-channel-policy')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-channel-policy', {'code': 'MODEL-C', 'skill': 'wheel', 'minimum_n': 2, 'click_alpha': 1, 'click_beta': 2, 'enroll_alpha': 1, 'enroll_beta': 2, 'window': 60, 'owner': '公开学习组'}, 'duplicate_code')
        history = self.call('revisions-channel-policy', {'code': 'MODEL-C'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'MODEL-C')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-channel-policy', {'code': 'MODEL-C', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-channel-policy', {'code': 'MODEL-C'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-channel-policy', {'code': 'MODEL-C', 'if_revision': 1})
        self.assertNotIn('MODEL-C', [row['code'] for row in self.call('browse-channel-policy')['items']])
        changes = self.call('revisions-channel-policy', {'code': 'MODEL-C'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-channel-policy', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-channel-policy', {'skill': 'wheel'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'MODEL-C' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-channel-policy', {'code': 'MODEL-C', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-channel-policy', {'code': 'MODEL-C'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-channel-policy', {'code': 'MODEL-C', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-channel-policy', {'code': 'MODEL-C'})['revisions']), 1)

    def test_click_and_enrollment_use_different_denominators(self):
        row = self.call('recommend-class-trial-channel',{'code':'MODEL-C','at':800})['recommendations'][0]
        self.assertAlmostEqual(row['ctr'],0.4)
        self.assertAlmostEqual(row['cvr'],0.5)
        self.assertAlmostEqual(row['score'],0.2)

    def test_revoked_learner_consent_changes_sample_to_prior(self):
        self.call('revise-lesson-impression',{'code':'IMP-01','if_revision':1,'consent':0})
        row = self.call('recommend-class-trial-channel',{'code':'MODEL-C','at':800})['recommendations'][0]
        self.assertFalse(row['mature'])
        self.assertAlmostEqual(row['cvr'],1/3,places=6)

    def test_full_course_filters_mature_high_conversion_channel(self):
        self.call('revise-clinic-class',{'code':'WHEEL-1','if_revision':1,'reserved':8})
        state = self.call('recommend-class-trial-channel',{'code':'MODEL-C','at':800})
        self.assertEqual(state['recommendations'],[])
        self.assertEqual(state['blocked'][0]['reason'],'full')

    def test_same_class_across_channels_does_not_duplicate_enrollment(self):
        self.call('register-trial-channel',{'code':'CH-ALT','course':'WHEEL-1','surface':'newsletter',
                  'audience':'adult','published':600,'pause_at':850,'version_note':'第二触点'})
        self.call('register-lesson-impression',{'code':'IMP-ALT','channel':'CH-ALT','learner':'A-311',
                  'seen':630,'detail_at':634,'group_key':'session-W2','consent':1,'source_id':'alternate-01'})
        self.call('register-attendance-record',{'code':'ATT-ALT','impression':'IMP-ALT','course':'WHEEL-1',
                  'learner':'A-311','walkin_at':640,'signed_at':663,'event_tag':'W-BOOK-18','state':'signed'})
        original = self.call('attribute-trial-enrollment',{'channel':'CH-L','at':800,'lag':60})
        duplicate = self.call('attribute-trial-enrollment',{'channel':'CH-ALT','at':800,'lag':60})
        self.assertEqual(original['enrollments'],1)
        self.assertEqual(duplicate['enrollments'],0)

    def test_mature_channel_is_promoted(self):
        result = self.call('recommend-class-trial-channel', {'code': 'MODEL-C', 'at': 800})
        self.assertEqual(result['status'], 'can_promote')
