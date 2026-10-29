"""Analytic Jacobian and hard-domain references, including exact zero columns."""
import unittest
import numpy as np
from sim.processnet.bounded_jacobian import BoundedNumericalJacobian,ResetFactorJacobian,local_increment
from sim.processnet.state_domains import StateDomain


class BoundedJacobianTests(unittest.TestCase):
    def test_reset_factor_keeps_zero_column_probes_local_across_repeated_jacobians(self):
        observed=[]
        def rhs(t,x):
            observed.append(x[1]);return np.array([5.-x[0],0.])
        jac=ResetFactorJacobian(rhs,[1e-9,1e-9],[StateDomain(1,'tank.level',0.,1.)])
        x=np.array([.1,.0334320436003057])
        for _ in range(220):np.testing.assert_allclose(jac(0.,x)[:,1],0.)
        self.assertLess(max(abs(v-x[1]) for v in observed),1e-7)

    def test_linear_matrix_with_declared_units(self):
        matrix=np.array([[-1000.,2.],[3.,-4.]])
        jac=BoundedNumericalJacobian(lambda t,x:matrix@x,[1e5,1.],relative_step=2**-26)
        values=np.array([1e5,.03]);before=values.copy()
        np.testing.assert_allclose(jac(0.,values),matrix,atol=.1,rtol=1e-7)
        np.testing.assert_array_equal(values,before)

    def test_zero_column_never_grows_probe_out_of_tank(self):
        observed=[]
        def rhs(time,x):
            self.assertTrue(0<=x[1]<=1)
            observed.append(x.copy());return np.array([5.-x[0],0.])
        jac=BoundedNumericalJacobian(rhs,[1.,1.],[StateDomain(1,'tank.level',0.,1.)])
        values=np.array([.1,.0334320436003057])
        for _ in range(220):
            result=jac(0.,values);np.testing.assert_allclose(result[:,1],0.)
        self.assertLessEqual(max(abs(x[1]-values[1]) for x in observed),2**-26*(1+1e-7))

    def test_one_sided_probe_at_upper_bound(self):
        self.assertLess(local_increment(1.,1.,0.,1.,2**-26),0)
        self.assertGreater(local_increment(0.,1.,0.,1.,2**-26),0)
        with self.assertRaises(ValueError):local_increment(1.,1.,1.,1.,2**-26)


if __name__=='__main__':unittest.main()
