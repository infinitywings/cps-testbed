"""Analytic ODE and event references for the optional Radau/FMI driver."""
import math
from types import SimpleNamespace
import unittest

import numpy as np

from sim.processnet.internal_steps import InternalStepMaster
from sim.processnet.model_exchange import ModelExchange
from sim.processnet.radau_driver import RadauInternalDriver
from sim.processnet.state_domains import StateDomain


class FMU:
    def __init__(self,kind):
        self.kind=kind;self.time=0.;self.state=1. if kind=='stiff' else 0.;self.phase=0
        self.derivative_calls=0
    def setTime(self,time):self.time=time
    def setContinuousStates(self,values,size):self.state=float(values[0])
    def getContinuousStates(self,values,size):values[0]=self.state
    def getDerivatives(self,values,size):
        self.derivative_calls+=1
        values[0]=(-1000*(self.state-math.cos(self.time))-math.sin(self.time)) if self.kind=='stiff' else (2. if self.phase else 1.)
    def getEventIndicators(self,values,size):
        if size:values[0]=1. if self.phase else self.time-.35


def setup(kind,jacobian='adaptive'):
    owner=ModelExchange.__new__(ModelExchange);owner.integration_mode='radau';owner._failed=False
    owner.fmu=FMU(kind);owner.time=0.;owner.next_event_time=math.inf;owner.events=0
    owner.max_step=.1;owner.tolerance=1e-10;owner.evaluation_domains=()
    owner.radau_jacobian=jacobian;owner.jacobian_relative_step=2**-26
    owner.jacobian_geometry={}
    owner.declared_state_domains=(StateDomain(0,'x',-10.,10.),)
    owner.rejected_trial_count=0;owner.first_rejected_trials=[];owner.trace=[]
    owner.description=SimpleNamespace(numberOfContinuousStates=1,numberOfEventIndicators=0 if kind=='stiff' else 1,
        modelExchange=SimpleNamespace(needsCompletedIntegratorStep=True))
    def nominal():
        def fill(values,size):values[0]=1.
        return fill
    owner._nominal_callback=nominal
    def completed():
        if owner.time!=owner.fmu.time:raise AssertionError('Uncommitted time at callback')
        owner.trace.append((owner.time,owner.fmu.state,owner.fmu.phase))
        return False,False
    owner.fmu.completedIntegratorStep=completed
    owner.fmu.enterEventMode=lambda:None
    def iterate():owner.fmu.phase=1;owner.next_event_time=math.inf
    owner._iterate=iterate
    driver=RadauInternalDriver(owner);owner.solver=driver;owner.internal_driver=driver
    owner.internal_master=InternalStepMaster(owner,driver,10000)
    return owner,driver


class RadauDriverTests(unittest.TestCase):
    def test_reset_factor_driver_against_same_exact_solution(self):
        owner,driver=setup('stiff','reset');owner.step(1.)
        self.assertAlmostEqual(owner.fmu.state,math.cos(1.),delta=1e-8)
        self.assertEqual(driver.diagnostics()['jacobian_policy'],'reset')

    def test_bounded_jacobian_driver_against_same_exact_solution(self):
        owner,driver=setup('stiff','bounded');owner.step(1.)
        self.assertAlmostEqual(owner.fmu.state,math.cos(1.),delta=1e-8)
        self.assertEqual(driver.diagnostics()['jacobian_policy'],'bounded')
        self.assertEqual(driver.accepted_total,len(owner.trace))

    def test_stiff_tracking_against_exact_cosine_without_output_restarts(self):
        owner,driver=setup('stiff')
        for _ in range(10):owner.step(.1)
        self.assertAlmostEqual(owner.fmu.state,math.cos(1.),delta=1e-8)
        self.assertEqual(driver.resets,0)
        self.assertEqual(len(owner.trace),driver.accepted_total)
        self.assertGreater(driver.accepted_total,10)

    def test_root_localized_before_callback_and_discrete_derivative_change(self):
        owner,driver=setup('event');owner.step(1.)
        self.assertEqual(owner.events,1);self.assertEqual(driver.resets,1)
        self.assertAlmostEqual(owner.fmu.state,1.65,delta=1e-8)
        old=[r for r in owner.trace if r[2]==0]
        self.assertAlmostEqual(old[-1][0],.35,delta=1e-13)
        self.assertAlmostEqual(old[-1][1],.35,delta=1e-9)
        self.assertTrue(all(r[0]<=.35+1e-13 for r in old))

    def test_illegal_property_trial_is_not_written_into_fmu(self):
        owner,driver=setup('stiff');owner.evaluation_domains=(StateDomain(0,'x',.01,2.),)
        state,time,calls=owner.fmu.state,owner.fmu.time,owner.fmu.derivative_calls
        derivative=driver._rhs(.1,np.array([-1.]))
        self.assertTrue(np.isnan(derivative).all())
        self.assertEqual((owner.fmu.state,owner.fmu.time,owner.fmu.derivative_calls),(state,time,calls))
        self.assertEqual(owner.rejected_trial_count,1)

    def test_nonfinite_trial_is_rejected_before_any_fmu_write(self):
        owner,driver=setup('stiff');before=owner.fmu.time,owner.fmu.state,owner.fmu.derivative_calls
        self.assertTrue(np.isnan(driver._rhs(.1,np.array([np.nan]))).all())
        self.assertEqual((owner.fmu.time,owner.fmu.state,owner.fmu.derivative_calls),before)


if __name__=='__main__':unittest.main()
