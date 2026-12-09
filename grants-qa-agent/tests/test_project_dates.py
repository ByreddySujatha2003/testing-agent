from datetime import date
import random
import unittest
from unittest.mock import patch

from qa_agent.runner import Runner


class GeneratedProjectDateTests(unittest.TestCase):
    def generated(self, today, first_year, last_year, seed):
        class Today(date):
            @classmethod
            def today(cls):
                return today

        options = {'first_year': first_year, 'last_year': last_year,
                   'statuses': [{'value': '41', 'label': 'Applied'}]}
        rng = random.Random(seed)
        with patch('qa_agent.runner.date', Today), patch('qa_agent.runner.secrets.randbelow', side_effect=rng.randrange):
            fields = Runner.generated_project_fields(options)
        self.assertEqual(Runner._validated_project_fields(fields, options), fields)
        start, end, award = (date.fromisoformat(fields[key]) for key in ('start', 'end', 'award_received'))
        periods = [date(year, month, 1) for year in range(start.year, end.year + 1)
                   for month in (4, 10) if start < date(year, month, 1) <= end]
        # A partially covered period also produces a report, as in countColumns().
        self.assertIn(1 + len(periods), (2, 3))
        self.assertTrue(start <= award <= end)
        return start, end

    def test_generated_ranges_vary_and_span_multiple_reporting_periods_at_calendar_boundaries(self):
        for today in (date(2028, 1, 1), date(2028, 2, 29), date(2028, 3, 31), date(2028, 4, 1),
                      date(2028, 9, 30), date(2028, 10, 1), date(2028, 12, 31)):
            with self.subTest(today=today):
                ranges = [self.generated(today, 2020, 2040, seed) for seed in range(12)]
                self.assertGreater(len(set(ranges)), 1)
                for start, end in ranges:
                    self.assertGreaterEqual((end - start).days, 90)
                    self.assertLess((end - start).days, 732)

    def test_narrow_past_and_future_calendars_still_offer_april_and_october(self):
        for first, last in ((2028, 2028), (2020, 2020), (2035, 2035), (2027, 2028)):
            for seed in range(8):
                with self.subTest(years=(first, last), seed=seed):
                    self.generated(date(2028, 12, 31), first, last, seed)
