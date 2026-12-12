"""保养班正午停招后的归因对账、暂排占补、快速查询与定班退还。"""
import time

from tests.setup_case import Scenario

NOON = 1200


class PlacementScenario(Scenario):
    def setUp(self):
        super().setUp()
        self.call('register-clinic-class', {'code': 'CARE-1', 'skill': 'care', 'level': 1, 'starts': 1300, 'cutoff': NOON, 'capacity': 40, 'reserved': 0, 'room': '本馆保养教室'})
        self.call('register-clinic-class', {'code': 'CARE-2', 'skill': 'care', 'level': 1, 'starts': 1300, 'cutoff': NOON, 'capacity': 40, 'reserved': 0, 'room': '邻馆保养教室'})
        self.call('register-trial-channel', {'code': 'CH-CARE', 'course': 'CARE-1', 'surface': 'counter', 'audience': 'all', 'published': 600, 'pause_at': 1150, 'version_note': '试听柜台'})

    def sign(self, index, signed_at):
        learner = 'R-%03d' % index
        self.call('register-lesson-impression', {'code': 'IMP-' + learner, 'channel': 'CH-CARE', 'learner': learner, 'seen': 1000, 'detail_at': 1010, 'group_key': 'care-counter', 'consent': 1, 'source_id': 'sheet-%03d' % index})
        self.call('register-attendance-record', {'code': 'ATT-' + learner, 'impression': 'IMP-' + learner, 'course': 'CARE-1', 'learner': learner, 'walkin_at': signed_at - 5, 'signed_at': signed_at, 'event_tag': 'CARE-BOOK-%03d' % index, 'state': 'signed'})

    def counter_sheets(self):
        for index in range(32):
            self.sign(index, 1159)
        for index in range(32, 48):
            self.sign(index, NOON)

    def late_comers(self):
        for index in range(48, 56):
            self.sign(index, 1130 + index - 48)

    def register_fallback(self, subsidies=1, seats=40):
        self.call('register-placement-fallback', {'code': 'CARE-1', 'subsidies': subsidies, 'neighbor_class': 'CARE-2', 'neighbor_seats': seats})


class AttributionTests(PlacementScenario):
    def test_attribution_reconciles_with_pre_close_signatures(self):
        self.counter_sheets()
        self.register_fallback()
        result = self.call('tentative-class-placement', {'code': 'CARE-1'})
        self.assertEqual(result['reconciliation'], {'sheets': 48, 'attributed': 32, 'after_close': 16})
        self.assertEqual(result['headcount'], 32)

    def test_signature_at_noon_close_does_not_count(self):
        self.sign(1, 1199)
        self.sign(2, NOON)
        self.register_fallback()
        result = self.call('tentative-class-placement', {'code': 'CARE-1'})
        self.assertEqual(result['reconciliation'], {'sheets': 2, 'attributed': 1, 'after_close': 1})


class TentativeTests(PlacementScenario):
    def test_tentative_holds_last_subsidy_at_home(self):
        self.counter_sheets()
        self.register_fallback()
        result = self.call('tentative-class-placement', {'code': 'CARE-1'})
        self.assertEqual((result['status'], result['location']), ('tentative', 'home'))
        self.assertEqual(result['hold'], {'kind': 'subsidy', 'seats': 0})
        fallback = self.call('get-placement-fallback', {'code': 'CARE-1'})
        self.assertEqual((fallback['subsidies'], fallback['neighbor_seats']), (0, 40))

    def test_tentative_repeat_does_not_hold_twice(self):
        self.counter_sheets()
        self.register_fallback()
        first = self.call('tentative-class-placement', {'code': 'CARE-1'})
        again = self.call('tentative-class-placement', {'code': 'CARE-1'})
        self.assertEqual(again['hold'], first['hold'])
        self.assertEqual(self.call('get-placement-fallback', {'code': 'CARE-1'})['subsidies'], 0)

    def test_merge_first_reserves_a_seat_per_rider(self):
        self.counter_sheets()
        self.register_fallback()
        result = self.call('tentative-class-placement', {'code': 'CARE-1', 'policy': 'merge_first'})
        self.assertEqual(result['location'], 'neighbor')
        self.assertEqual(result['hold'], {'kind': 'seats', 'seats': 32})
        fallback = self.call('get-placement-fallback', {'code': 'CARE-1'})
        self.assertEqual((fallback['subsidies'], fallback['neighbor_seats']), (1, 8))

    def test_full_class_goes_home_without_fallback(self):
        for index in range(40):
            self.sign(index, 1150)
        result = self.call('tentative-class-placement', {'code': 'CARE-1'})
        self.assertEqual((result['location'], result['hold']['kind']), ('home', 'none'))

    def test_short_class_without_fallback_is_rejected(self):
        self.counter_sheets()
        self.rejected('tentative-class-placement', {'code': 'CARE-1'}, 'missing_fallback')

    def test_fallback_smaller_than_class_is_rejected(self):
        self.counter_sheets()
        self.register_fallback(subsidies=0, seats=30)
        self.rejected('tentative-class-placement', {'code': 'CARE-1'}, 'insufficient_fallback')
        self.rejected('get-class-placement', {'code': 'CARE-1'}, 'missing_placement')

    def test_forty_queries_meet_latency_budget(self):
        self.counter_sheets()
        self.register_fallback()
        self.call('tentative-class-placement', {'code': 'CARE-1'})
        durations = []
        for _ in range(40):
            started = time.perf_counter()
            result = self.call('get-class-placement', {'code': 'CARE-1'}, 'viewer')
            durations.append(time.perf_counter() - started)
            self.assertEqual((result['headcount'], result['location']), (32, 'home'))
        within = sum(1 for duration in durations if duration <= 0.006)
        self.assertGreaterEqual(within, 38, f'only {within}/40 queries within 6ms, slowest: {sorted(durations)[-5:]}')


class FinalizeTests(PlacementScenario):
    def test_finalize_releases_subsidy_once_and_retry_keeps_receipt(self):
        self.counter_sheets()
        self.register_fallback()
        self.call('tentative-class-placement', {'code': 'CARE-1'})
        self.late_comers()
        self.assertEqual(self.call('get-class-placement', {'code': 'CARE-1'})['headcount'], 40)
        receipt = self.call('finalize-class-placement', {'code': 'CARE-1'})
        self.assertEqual((receipt['status'], receipt['headcount'], receipt['final_location']), ('final', 40, 'home'))
        self.assertEqual(receipt['tentative_location'], 'home')
        self.assertEqual(receipt['released'], {'kind': 'subsidy', 'seats': 0})
        self.assertEqual(self.call('get-placement-fallback', {'code': 'CARE-1'})['subsidies'], 1)
        retry = self.call('finalize-class-placement', {'code': 'CARE-1'})
        self.assertEqual(retry, receipt)
        self.assertEqual(self.call('get-placement-fallback', {'code': 'CARE-1'})['subsidies'], 1)
        placement = self.call('get-class-placement', {'code': 'CARE-1'})
        self.assertEqual((placement['status'], placement['tentative_location']), ('final', 'home'))
        history = self.call('revisions-class-placement', {'code': 'CARE-1'})['revisions']
        self.assertEqual([entry['action'] for entry in history], ['final', 'tentative'])
        self.assertEqual(history[-1]['snapshot']['location'], 'home')

    def test_finalize_returns_neighbor_seats_and_keeps_first_location(self):
        self.counter_sheets()
        self.register_fallback()
        self.call('tentative-class-placement', {'code': 'CARE-1', 'policy': 'merge_first'})
        self.late_comers()
        receipt = self.call('finalize-class-placement', {'code': 'CARE-1'})
        self.assertEqual((receipt['final_location'], receipt['tentative_location']), ('home', 'neighbor'))
        self.assertEqual(receipt['released'], {'kind': 'seats', 'seats': 32})
        fallback = self.call('get-placement-fallback', {'code': 'CARE-1'})
        self.assertEqual((fallback['subsidies'], fallback['neighbor_seats']), (1, 40))
        retry = self.call('finalize-class-placement', {'code': 'CARE-1'})
        self.assertEqual(retry, receipt)
        self.assertEqual(self.call('get-placement-fallback', {'code': 'CARE-1'})['neighbor_seats'], 40)
        placement = self.call('get-class-placement', {'code': 'CARE-1'})
        self.assertEqual((placement['location'], placement['tentative_location']), ('home', 'neighbor'))

    def test_finalize_while_short_keeps_the_hold(self):
        self.counter_sheets()
        self.register_fallback()
        self.call('tentative-class-placement', {'code': 'CARE-1'})
        receipt = self.call('finalize-class-placement', {'code': 'CARE-1'})
        self.assertEqual((receipt['headcount'], receipt['final_location']), (32, 'home'))
        self.assertEqual(receipt['released'], {'kind': 'none', 'seats': 0})
        self.assertEqual(self.call('get-placement-fallback', {'code': 'CARE-1'})['subsidies'], 0)

    def test_finalize_requires_tentative_placement(self):
        self.rejected('finalize-class-placement', {'code': 'CARE-1'}, 'missing_placement')


class FallbackRegistrationTests(PlacementScenario):
    def test_duplicate_fallback_registration_keeps_original(self):
        self.register_fallback()
        self.rejected('register-placement-fallback', {'code': 'CARE-1', 'subsidies': 3, 'neighbor_class': 'CARE-2', 'neighbor_seats': 10}, 'duplicate_code')
        self.assertEqual(self.call('get-placement-fallback', {'code': 'CARE-1'})['subsidies'], 1)

    def test_neighbor_must_differ_from_placed_class(self):
        self.rejected('register-placement-fallback', {'code': 'CARE-1', 'subsidies': 1, 'neighbor_class': 'CARE-1', 'neighbor_seats': 40}, 'invalid_field')

    def test_unknown_fields_rejected(self):
        self.rejected('tentative-class-placement', {'code': 'CARE-1', 'surge': 1}, 'unknown_fields')

    def test_viewer_may_query_but_not_schedule(self):
        self.counter_sheets()
        self.register_fallback()
        self.rejected('tentative-class-placement', {'code': 'CARE-1'}, 'forbidden', 'viewer')
        self.rejected('finalize-class-placement', {'code': 'CARE-1'}, 'forbidden', 'viewer')
        self.rejected('register-placement-fallback', {'code': 'CARE-2', 'subsidies': 1, 'neighbor_class': 'CARE-1', 'neighbor_seats': 40}, 'forbidden', 'viewer')
        self.call('tentative-class-placement', {'code': 'CARE-1'})
        self.assertEqual(self.call('get-class-placement', {'code': 'CARE-1'}, 'viewer')['location'], 'home')
