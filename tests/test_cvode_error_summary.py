"""Check numerical error aggregation against an independent analytic vector."""
import math
import unittest

from sim.processnet.cvode_diagnostics import summarize_local_errors


class CVodeErrorSummaryTests(unittest.TestCase):
    def test_known_three_component_rms_and_ranking(self):
        r=summarize_local_errors(['p','T','m'],[2.,3.,4.],[1.5,-4/3,3.])
        self.assertAlmostEqual(r['weighted_rms'],13/math.sqrt(3))
        self.assertEqual([x['name'] for x in r['states']],['m','T','p'])
        self.assertAlmostEqual(sum(x['squared_error_share'] for x in r['states']),1.)

    def test_nonfinite_or_nonpositive_weights_and_misalignment_fail(self):
        for names,weights,errors in [([],[],[]),(['p'],[],[]),(['p'],[0.],[1.]),
                (['p'],[-1.],[1.]),(['p'],[float('inf')],[1.]),(['p'],[1.],[float('nan')]),
                (['p'],[1e308],[1e308])]:
            with self.assertRaises(ValueError):summarize_local_errors(names,weights,errors)


if __name__=='__main__':unittest.main()
