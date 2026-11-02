within ;
package CPSWetBuildings "Pinned Buildings 14 mover candidate; no equivalence to legacy pump is assumed"
  package Medium = CPSWetMaterial.Medium;

  model ObservableMover
    parameter Real nominalVolumeFlow=.00012,shutoffHead=3;
    replaceable package MoverMedium=CPSWetMaterial.Medium;
    extends Buildings.Fluid.Movers.SpeedControlled_y(
      redeclare package Medium=MoverMedium,
      final energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      final addPowerToMedium=true,final use_riseTime=false,
      final tau=.0005*rho_default/_m_flow_nominal,
      final C_nominal={1e-6},
      per(pressure(V_flow={0,nominalVolumeFlow,2*nominalVolumeFlow},
          dp=Medium.density(Medium.setState_pTX(100000,298.15))*9.81*shutoffHead*{1,.7,0}),
        etaHydMet=Buildings.Fluid.Movers.BaseClasses.Types.HydraulicEfficiencyMethod.Efficiency_VolumeFlowRate,
        efficiency(V_flow={nominalVolumeFlow},eta={.65}),
        etaMotMet=Buildings.Fluid.Movers.BaseClasses.Types.MotorEfficiencyMethod.Efficiency_VolumeFlowRate,
        motorEfficiency(V_flow={nominalVolumeFlow},eta={1}),motorCooledByFluid=true));
    output Real storedMass=vol.m,storedTracer=vol.mC[1],storedEnergy=vol.U;
    output Real storedVolume=vol.V,fluidTemperature=vol.T,fluidPressure=vol.p;
    output Real energyIntoFluidRate=prePow.Q_flow;
  end ObservableMover;

  package PTMedium
    "Same inherited fluid/transport laws; only BaseProperties state-selection metadata differs"
    extends CPSWetMaterial.Medium;
    redeclare model extends BaseProperties(
      p(stateSelect=StateSelect.always),T(stateSelect=StateSelect.always))
    end BaseProperties;
  end PTMedium;

  model PTObservableMover
    "Identical balances with explicit pressure/temperature integration coordinates"
    extends ObservableMover(redeclare package MoverMedium=PTMedium);
  end PTObservableMover;

  model Pump
    replaceable model MoverModel=ObservableMover;
    parameter Real initialFraction=0,nominalVolumeFlow=.00012,shutoffHead=3;
    parameter Real initialPressure=100000+9.81*(1/.03-Medium.density(Medium.setState_pTX(100000,298.15))*.005);
    MoverModel mover(nominalVolumeFlow=nominalVolumeFlow,shutoffHead=shutoffHead,
      p_start=initialPressure,T_start=298.15,C_start={initialFraction});
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Blocks.Interfaces.RealInput command;
    CPSProcess.Actuator drive(tau=1,rate=.5);
    Modelica.Fluid.Valves.ValveIncompressible dischargeCheck(redeclare package Medium=Medium,
      m_flow_nominal=.12,dp_nominal=200,checkValve=true,allowFlowReversal=false);
    output Real mass=mover.storedMass,tracerMass=mover.storedTracer,energy=mover.storedEnergy;
    output Real work(start=0,fixed=true,nominal=1000)
      "Declared fluid energy input, includes hydraulic work and dissipation; not an electric-energy claim";
    output Real electricalEnergy(start=0,fixed=true,nominal=1000);
    output Real actualRPM=1800*mover.y_actual,temperature=mover.fluidTemperature,pressure=mover.fluidPressure;
  equation
    assert(abs(mover.storedVolume-.0005)<1e-12,"Declared pump fluid volume must be retained");
    connect(inlet,mover.port_a);connect(mover.port_b,dischargeCheck.port_a);
    connect(dischargeCheck.port_b,outlet);dischargeCheck.opening=1;
    drive.command=command;mover.y=drive.position;
    der(work)=mover.energyIntoFluidRate;der(electricalEnergy)=mover.P;
  end Pump;

  model PTPump
    extends Pump(redeclare model MoverModel=PTObservableMover);
  end PTPump;

  model PreparationLine
    "Reusable exact physical configuration of the v15 cold candidate line"
    extends CPSWetProduction.PreparationLine(
      redeclare model PumpModel=Pump,useSuction=true,
      mix1(useExtensiveStates=false,stock(use_Re=true)),
      mix2(useExtensiveStates=false,stock(use_Re=true)),
      suction(useExtensiveStates=false),
      circulation(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.av_b),
      equalizer(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.a_v_b),
      waterFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
      stockFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
      toReactor(useExtensiveStates=false,solveEquilibriumInitial=true),
      toBuffer(useExtensiveStates=false,solveEquilibriumInitial=true),
      toReceiver(useExtensiveStates=false,solveEquilibriumInitial=true),
      reactor(useExtensiveStates=false,stock(use_Re=true)),
      buffer(useExtensiveStates=false,stock(use_Re=true)),
      receiver(useExtensiveStates=false,stock(use_Re=true)));
  end PreparationLine;

  model ColdReference
    "Connected cold commissioning candidate; not thermal release or whole-factory admission"
    extends CPSWetProduction.ColdReference(
      water(redeclare model PumpModel=Pump,useSuction=true,useExtensiveStates=false,
        raw(stock(use_Re=true))),
      stock(redeclare model PumpModel=Pump,useSuction=true,useExtensiveStates=false,
        raw(stock(use_Re=true))),
      A(redeclare model PumpModel=Pump,useSuction=true,
        mix1(useExtensiveStates=false,stock(use_Re=true)),
        mix2(useExtensiveStates=false,stock(use_Re=true)),
        suction(useExtensiveStates=false),
        circulation(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.av_b),
        equalizer(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.a_v_b),
        waterFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
        stockFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
        toReactor(useExtensiveStates=false,solveEquilibriumInitial=true),
        toBuffer(useExtensiveStates=false,solveEquilibriumInitial=true),
        toReceiver(useExtensiveStates=false,solveEquilibriumInitial=true),
        reactor(useExtensiveStates=false,stock(use_Re=true)),
        buffer(useExtensiveStates=false,stock(use_Re=true)),
        receiver(useExtensiveStates=false,stock(use_Re=true))),
      B(redeclare model PumpModel=Pump,useSuction=true,
        mix1(useExtensiveStates=false,stock(use_Re=true)),
        mix2(useExtensiveStates=false,stock(use_Re=true)),
        suction(useExtensiveStates=false),
        circulation(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.av_b),
        equalizer(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.a_v_b),
        waterFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
        stockFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
        toReactor(useExtensiveStates=false,solveEquilibriumInitial=true),
        toBuffer(useExtensiveStates=false,solveEquilibriumInitial=true),
        toReceiver(useExtensiveStates=false,solveEquilibriumInitial=true),
        reactor(useExtensiveStates=false,stock(use_Re=true)),
        buffer(useExtensiveStates=false,stock(use_Re=true)),
        receiver(useExtensiveStates=false,stock(use_Re=true))));
  end ColdReference;

  partial model PTPreparationLineHardware
    "Same physical PT line configuration without the embedded cold recipe"
    extends CPSWetProduction.PreparationLineHardware(
      redeclare replaceable model PumpModel=PTPump,useSuction=true,
      mix1(useExtensiveStates=false,stock(use_Re=true)),
      mix2(useExtensiveStates=false,stock(use_Re=true)),
      suction(useExtensiveStates=false),
      circulation(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.av_b),
      equalizer(useExtensiveStates=false,modelStructure=Modelica.Fluid.Types.ModelStructure.a_v_b),
      waterFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
      stockFeed(useExtensiveStates=false,solveEquilibriumInitial=true),
      toReactor(useExtensiveStates=false,solveEquilibriumInitial=true),
      toBuffer(useExtensiveStates=false,solveEquilibriumInitial=true),
      toReceiver(useExtensiveStates=false,solveEquilibriumInitial=true),
      reactor(useExtensiveStates=false,stock(use_Re=true)),
      buffer(useExtensiveStates=false,stock(use_Re=true)),
      receiver(useExtensiveStates=false,stock(use_Re=true)));
  end PTPreparationLineHardware;

  model PTColdReference
    "Original connected cold graph with only the four mover coordinate profiles changed"
    extends ColdReference(
      water(redeclare model PumpModel=PTPump),stock(redeclare model PumpModel=PTPump),
      A(redeclare model PumpModel=PTPump),B(redeclare model PumpModel=PTPump));
  end PTColdReference;
  annotation(uses(Modelica(version="4.1.0"),Buildings(version="14.0.0")));
end CPSWetBuildings;
