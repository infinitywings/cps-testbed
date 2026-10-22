within ;
model CPSFactorySupplyStorage
  "Versioned factory with finite water storage in the supply pump"
  parameter Modelica.Units.SI.Volume supplyPumpVolume(min=0.00025,max=0.001)=0.0005
    "Declared 0.5 L wetted hold-up, sensitivity 0.25-1 L; not equipment calibration";
  extends CPSProcess.FactoryNetwork(supply(pump(
    // The immediately downstream filter already has a check valve. Keeping
    // both creates redundant unilateral constraints at exact zero flow.
    // Its incompressible continuity still prevents reverse pump flow.
    checkValve=false,
    V=supplyPumpVolume,
    energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
    massDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,
    medium(T(stateSelect=StateSelect.always),p(stateSelect=StateSelect.never)))));
  output Modelica.Units.SI.Temperature supplyPumpT=supply.pump.medium.T;
  output Modelica.Units.SI.Mass supplyPumpM=supply.pump.m;
  output Modelica.Units.SI.Energy supplyPumpU=supply.pump.U;
  output Modelica.Units.SI.Mass supplyTankM=supply.tank.m;
  output Modelica.Units.SI.Energy supplyTankU=supply.tank.U;
  output Modelica.Units.SI.MassFlowRate supplyPumpFlow=supply.pump.port_a.m_flow;
  output Modelica.Units.SI.Power supplyPumpPower=supply.pump.W_total;
  annotation(uses(Modelica(version="4.1.0")),experiment(Tolerance=1e-9));
end CPSFactorySupplyStorage;
