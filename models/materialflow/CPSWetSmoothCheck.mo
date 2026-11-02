within ;
package CPSWetSmoothCheck "Opt-in candidate: smooth leaking Buildings 14 check valves at every check site; originals unchanged"
  package Medium = CPSWetMaterial.Medium;
  // Library defaults of Buildings.Fluid.FixedResistances.CheckValve, not supplier data.
  constant Real leakage=0.001 "Kv(closed)/Kv(open)";
  constant Real closingFraction=0.5 "dpValve_closing/dpValve_nominal";

  model MeteredPipe
    "CPSWetProduction.MeteredPipe with only its downstream check replaced"
    parameter Real nominalFlow(unit="kg/s")=.06;
    parameter Real nominalDrop(unit="Pa")=4000;
    parameter Real rise(unit="m")=-.4;
    parameter Real diameter(unit="m")=.008;
    parameter Real initialFraction=0;
    parameter Real initialTemperature(unit="K")=298.15;
    parameter Boolean useExtensiveStates=true;
    parameter Boolean solveEquilibriumInitial=false;
    parameter Modelica.Fluid.Types.ModelStructure modelStructure=Modelica.Fluid.Types.ModelStructure.av_vb;
    parameter Real initialOutletPressure(unit="Pa")=100000+9.81*(1/.03-Medium.density(Medium.setState_pTX(100000,298.15))*.005);
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Blocks.Interfaces.RealInput command;
    Modelica.Fluid.Valves.ValveIncompressible valve(redeclare package Medium=Medium,
      m_flow_nominal=nominalFlow,dp_nominal=nominalDrop,
      checkValve=true,allowFlowReversal=false);
    CPSWetProduction.HoldPipe retained(rise=rise,diameter=diameter,initialFraction=initialFraction,
      initialTemperature=initialTemperature,
      initialPressure=initialOutletPressure+Medium.density(Medium.setState_pTX(initialOutletPressure,initialTemperature))*9.81*rise,
      initialOutletPressure=initialOutletPressure,modelStructure=modelStructure,useExtensiveStates=useExtensiveStates,
      solveEquilibriumInitial=solveEquilibriumInitial);
    Buildings.Fluid.FixedResistances.CheckValve check(redeclare package Medium=Medium,
      m_flow_nominal=nominalFlow,dpValve_nominal=200,l=leakage,dpValve_closing=closingFraction*200);
    CPSProcess.Actuator drive(tau=.2,rate=5);
    output Real mass=retained.mass,tracerMass=retained.tracerMass,energy=retained.energy;
    output Real mechanicalExchange=retained.mechanicalExchange;
    output Real massFlow=-check.port_b.m_flow;
    output Real transferredMass(start=0,fixed=true);
    output Real transferredTracer(start=0,fixed=true,nominal=1e-5);
    output Real transferredEnthalpy(start=0,fixed=true,nominal=1e6);
  equation
    connect(inlet,valve.port_a);connect(valve.port_b,retained.inlet);
    connect(retained.outlet,check.port_a);connect(check.port_b,outlet);
    drive.command=command;valve.opening=drive.position;
    der(transferredMass)=massFlow;
    der(transferredTracer)=noEvent(massFlow*actualStream(check.port_b.C_outflow[1]));
    der(transferredEnthalpy)=noEvent(massFlow*actualStream(check.port_b.h_outflow));
  end MeteredPipe;

  model Pump
    "CPSWetBuildings.Pump with only its discharge check replaced"
    replaceable model MoverModel=CPSWetBuildings.ObservableMover;
    parameter Real initialFraction=0,nominalVolumeFlow=.00012,shutoffHead=3;
    parameter Real initialPressure=100000+9.81*(1/.03-Medium.density(Medium.setState_pTX(100000,298.15))*.005);
    MoverModel mover(nominalVolumeFlow=nominalVolumeFlow,shutoffHead=shutoffHead,
      p_start=initialPressure,T_start=298.15,C_start={initialFraction});
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Blocks.Interfaces.RealInput command;
    CPSProcess.Actuator drive(tau=1,rate=.5);
    Buildings.Fluid.FixedResistances.CheckValve dischargeCheck(redeclare package Medium=Medium,
      m_flow_nominal=.12,dpValve_nominal=200,l=leakage,dpValve_closing=closingFraction*200);
    output Real mass=mover.storedMass,tracerMass=mover.storedTracer,energy=mover.storedEnergy;
    output Real work(start=0,fixed=true,nominal=1000)
      "Declared fluid energy input, includes hydraulic work and dissipation; not an electric-energy claim";
    output Real electricalEnergy(start=0,fixed=true,nominal=1000);
    output Real actualRPM=1800*mover.y_actual,temperature=mover.fluidTemperature,pressure=mover.fluidPressure;
  equation
    assert(abs(mover.storedVolume-.0005)<1e-12,"Declared pump fluid volume must be retained");
    connect(inlet,mover.port_a);connect(mover.port_b,dischargeCheck.port_a);
    connect(dischargeCheck.port_b,outlet);
    drive.command=command;mover.y=drive.position;
    der(work)=mover.energyIntoFluidRate;der(electricalEnergy)=mover.P;
  end Pump;

  model PTPump
    extends Pump(redeclare model MoverModel=CPSWetBuildings.PTObservableMover);
  end PTPump;

  model FeedLineInput
    "CPSNativeLine.FeedLineInput with smooth leaking checks; same states, inputs and controls otherwise"
    extends CPSNativeLine.FeedLineInput(
      water(redeclare model PumpModel=PTPump,redeclare model PipeModel=MeteredPipe),
      stock(redeclare model PumpModel=PTPump,redeclare model PipeModel=MeteredPipe),
      line(redeclare each model PumpModel=PTPump,redeclare each model PipeModel=MeteredPipe));
  end FeedLineInput;

  model FeedLineReference
    "Offline fixed-programme reference of the same candidate plant"
    extends CPSNativeLine.FeedLineReference(redeclare model PlantModel=FeedLineInput);
  end FeedLineReference;
end CPSWetSmoothCheck;
