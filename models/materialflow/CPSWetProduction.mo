within ;
package CPSWetProduction "Connected finite raw supply and dual preparation/transfer graph"
  package Medium = CPSWetMaterial.Medium;

  model TraceTank
    extends CPSTraceVessels.OpenTank(mC_scaled(each min=0));
  end TraceTank;

  model TracePump
    extends CPSTraceMachines.PrescribedPump(mC_scaled(each min=0));
  end TracePump;

  model Inventory
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Integer nPorts(min=1)=2;
    parameter Boolean useExtensiveStates=true;
    parameter Real initialMass=5,initialTemperature=298.15,initialFraction=0;
    parameter Real crossArea=.03,height=1.2;
    parameter Real rho0=Medium.density(Medium.setState_pTX(100000,initialTemperature));
    Modelica.Fluid.Interfaces.FluidPort_a ports[nPorts](redeclare each package Medium=Medium);
    Modelica.Thermal.HeatTransfer.Interfaces.HeatPort_a heatPort;
    TraceTank stock(redeclare package Medium=Medium,
      nPorts=nPorts,crossArea=crossArea,height=height,
      level_start=initialMass/(rho0*crossArea),T_start=initialTemperature,C_start={initialFraction},
      use_HeatTransfer=true,m(stateSelect=if useExtensiveStates then StateSelect.always else StateSelect.default,start=initialMass,nominal=20),
      U(stateSelect=if useExtensiveStates then StateSelect.always else StateSelect.default,nominal=1e6,
        start=initialMass*Medium.specificInternalEnergy(Medium.setState_pTX(100000,initialTemperature))),
      level(stateSelect=if useExtensiveStates then StateSelect.never else StateSelect.prefer),
      medium(T(stateSelect=if useExtensiveStates then StateSelect.never else StateSelect.prefer)),
      portsData=fill(CPSTraceVessels.BaseClasses.VesselPortsData(diameter=.008,height=.005),nPorts));
    output Real mass=stock.m,tracerMass=stock.mC[1],energy=stock.U;
    output Real fraction=stock.C[1],temperature=stock.medium.T,level=stock.level;
    output Real mechanicalExchange(start=0,fixed=true,nominal=100);
  equation
    connect(ports,stock.ports);connect(heatPort,stock.heatPort);
    der(mechanicalExchange)=stock.Wb_flow+sum(stock.ports_E_flow);
  end Inventory;

  model HoldPipe
    "Retained pipe; pressure/enthalpy/trace are physical stream connections"
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Real length(unit="m")=.5;
    parameter Real diameter(unit="m")=.008;
    parameter Real rise(unit="m")=0;
    parameter Real initialFraction=0;
    parameter Real initialTemperature(unit="K")=298.15;
    parameter Real initialPressure(unit="Pa")=100300;
    parameter Real initialOutletPressure(unit="Pa")=initialPressure-
      Medium.density(Medium.setState_pTX(initialPressure,initialTemperature))*9.81*rise;
    parameter Boolean useExtensiveStates=true;
    parameter Boolean solveEquilibriumInitial=false;
    parameter Modelica.Fluid.Types.ModelStructure modelStructure=Modelica.Fluid.Types.ModelStructure.av_vb;
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Fluid.Pipes.DynamicPipe pipe(redeclare package Medium=Medium,
      length=length,diameter=diameter,height_ab=rise,nNodes=2,
      modelStructure=modelStructure,
      ms(each stateSelect=if useExtensiveStates then StateSelect.always else StateSelect.default,each nominal=.05),
      Us(each stateSelect=if useExtensiveStates then StateSelect.always else StateSelect.default,each nominal=5000),
      massDynamics=if solveEquilibriumInitial then Modelica.Fluid.Types.Dynamics.DynamicFreeInitial else Modelica.Fluid.Types.Dynamics.FixedInitial,
      momentumDynamics=if solveEquilibriumInitial then Modelica.Fluid.Types.Dynamics.SteadyStateInitial else Modelica.Fluid.Types.Dynamics.FixedInitial,m_flow_start=0,
      T_start=initialTemperature,C_start={initialFraction},
      p_a_start=initialPressure,p_b_start=initialOutletPressure);
    Modelica.Blocks.Interfaces.RealOutput mass=sum(pipe.ms);
    Modelica.Blocks.Interfaces.RealOutput tracerMass=sum(pipe.mCs[:,1]);
    Modelica.Blocks.Interfaces.RealOutput energy=sum(pipe.Us);
    Modelica.Blocks.Interfaces.RealOutput mechanicalExchange(start=0,fixed=true,nominal=100);
  equation
    connect(inlet,pipe.port_a);connect(pipe.port_b,outlet);
    der(mechanicalExchange)=sum(pipe.Wb_flows);
  initial equation
    if solveEquilibriumInitial then
      assert(modelStructure==Modelica.Fluid.Types.ModelStructure.av_vb,"Equilibrium initializer requires av_vb storage at both ends");
      pipe.mediums[2].p=initialOutletPressure;
      pipe.flowModel.m_flows=zeros(size(pipe.flowModel.m_flows,1));
      for i in 1:2 loop
        pipe.Cs[i,1]=initialFraction;
      end for;
    end if;
  end HoldPipe;

  model OptionalSuction
    "A fixed configuration: actual retained pipe or an ideal connection, never a runtime stock reset"
    parameter Boolean enabled=false;
    parameter Real length=.15,initialFraction=0,initialPressure=100300;
    parameter Boolean useExtensiveStates=true;
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    HoldPipe stored(length=length,diameter=.012,initialFraction=initialFraction,
      initialPressure=initialPressure,modelStructure=Modelica.Fluid.Types.ModelStructure.a_v_b,
      useExtensiveStates=useExtensiveStates) if enabled;
    output Real mass=observed[1],tracerMass=observed[2],energy=observed[3],mechanicalExchange=observed[4];
  protected
    Modelica.Blocks.Interfaces.RealOutput observed[4];
    Modelica.Blocks.Sources.Constant absent[4](each k=0) if not enabled;
  equation
    if enabled then
      connect(inlet,stored.inlet);connect(stored.outlet,outlet);
    else
      connect(inlet,outlet);
    end if;
    connect(stored.mass,observed[1]);connect(stored.tracerMass,observed[2]);
    connect(stored.energy,observed[3]);connect(stored.mechanicalExchange,observed[4]);
    for i in 1:4 loop
      connect(absent[i].y,observed[i]);
    end for;
  end OptionalSuction;

  model MeteredPipe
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
    HoldPipe retained(rise=rise,diameter=diameter,initialFraction=initialFraction,
      initialTemperature=initialTemperature,
      initialPressure=initialOutletPressure+Medium.density(Medium.setState_pTX(initialOutletPressure,initialTemperature))*9.81*rise,
      initialOutletPressure=initialOutletPressure,modelStructure=modelStructure,useExtensiveStates=useExtensiveStates,
      solveEquilibriumInitial=solveEquilibriumInitial);
    Modelica.Fluid.Valves.ValveIncompressible check(redeclare package Medium=Medium,
      m_flow_nominal=nominalFlow,dp_nominal=200,checkValve=true,allowFlowReversal=false);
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
    drive.command=command;valve.opening=drive.position;check.opening=1;
    der(transferredMass)=massFlow;
    der(transferredTracer)=noEvent(massFlow*actualStream(check.port_b.C_outflow[1]));
    der(transferredEnthalpy)=noEvent(massFlow*actualStream(check.port_b.h_outflow));
  end MeteredPipe;

  model Pump
    "Finite 0.5 L dynamic pump; one downstream check, actual shaft work"
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Real initialFraction=0;
    parameter Real nominalVolumeFlow(unit="m3/s")=.00012;
    parameter Real shutoffHead(unit="m")=3;
    parameter Real initialPressure(unit="Pa")=100000+9.81*(1/.03-Medium.density(Medium.setState_pTX(100000,298.15))*.005);
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Blocks.Interfaces.RealInput command;
    TracePump pump(redeclare package Medium=Medium,
      use_N_in=true,N_nominal=1800,checkValve=false,allowFlowReversal=false,
      V=.0005,T_start=298.15,p_a_start=initialPressure,p_b_start=initialPressure,m_flow_start=0,
      C_start={initialFraction},
      massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      m(stateSelect=StateSelect.always,nominal=.5,
        start=.0005*Medium.density(Medium.setState_pTX(initialPressure,298.15))),
      U(stateSelect=StateSelect.always,nominal=50000,
        start=.0005*Medium.density(Medium.setState_pTX(initialPressure,298.15))*Medium.specificInternalEnergy(Medium.setState_pTX(initialPressure,298.15))),
      medium(p(stateSelect=StateSelect.never),T(stateSelect=StateSelect.never)),
      redeclare function flowCharacteristic=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.quadraticFlow(
        V_flow_nominal={0,nominalVolumeFlow,2*nominalVolumeFlow},
        head_nominal={shutoffHead,.7*shutoffHead,0}),
      redeclare function efficiencyCharacteristic=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.constantEfficiency(eta_nominal=.65));
    CPSProcess.Actuator drive(tau=1,rate=.5);
    Modelica.Fluid.Valves.ValveIncompressible dischargeCheck(redeclare package Medium=Medium,
      m_flow_nominal=.12,dp_nominal=200,checkValve=true,allowFlowReversal=false);
    output Real mass=pump.m,tracerMass=pump.mC[1],energy=pump.U;
    output Real work(start=0,fixed=true,nominal=1000);
    output Real actualRPM=pump.N;
  equation
    connect(inlet,pump.port_a);connect(pump.port_b,dischargeCheck.port_a);
    connect(dischargeCheck.port_b,outlet);dischargeCheck.opening=1;
    drive.command=command;pump.N_in=1800*drive.position;
    der(work)=pump.W_total;
  end Pump;

  model SharedSupply
    replaceable model PumpModel = Pump;
    replaceable model PipeModel = MeteredPipe "Bypass metered pipe; default is the original";
    parameter Real initialMass=150;
    parameter Real initialFraction=0;
    parameter Real area=.2;
    parameter Boolean useSuction=false;
    parameter Boolean usePortMomentum=false;
    parameter Boolean useExtensiveStates=true;
    parameter Real suctionLength(unit="m")=.15;
    parameter Real initialPressure(unit="Pa")=100000+9.81*(initialMass/area-Medium.density(Medium.setState_pTX(100000,298.15))*.005);
    Inventory raw(nPorts=2,initialMass=initialMass,initialFraction=initialFraction,
      crossArea=area,height=1.2,useExtensiveStates=useExtensiveStates);
    PumpModel pump(initialFraction=initialFraction,initialPressure=initialPressure);
    OptionalSuction suction(enabled=useSuction,length=suctionLength,initialFraction=initialFraction,
      initialPressure=initialPressure,useExtensiveStates=useExtensiveStates);
    HoldPipe header(length=1,diameter=.015,initialFraction=initialFraction,initialPressure=initialPressure,
      modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.a_v_b else Modelica.Fluid.Types.ModelStructure.av_vb,useExtensiveStates=useExtensiveStates);
    Modelica.Fluid.Valves.ValveIncompressible filter(redeclare package Medium=Medium,
      m_flow_nominal=.2,dp_nominal=2000,checkValve=false,allowFlowReversal=false);
    PipeModel bypass(nominalFlow=.02,nominalDrop=20000,rise=0,
      diameter=.006,initialFraction=initialFraction,initialOutletPressure=initialPressure,
      modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.av_b else Modelica.Fluid.Types.ModelStructure.av_vb,useExtensiveStates=useExtensiveStates);
    Modelica.Fluid.Interfaces.FluidPort_b branches[2](redeclare each package Medium=Medium);
    Modelica.Blocks.Interfaces.RealInput pumpCommand;
    Modelica.Blocks.Interfaces.RealInput filterFactor;
    output Real mass=raw.mass+pump.mass+header.mass+bypass.mass+suction.mass;
    output Real tracerMass=raw.tracerMass+pump.tracerMass+header.tracerMass+bypass.tracerMass+suction.tracerMass;
    output Real energy=raw.energy+pump.energy+header.energy+bypass.energy+suction.energy;
    output Real work=pump.work;
    output Real mechanicalExchange=raw.mechanicalExchange+header.mechanicalExchange+bypass.mechanicalExchange+suction.mechanicalExchange;
    output Real pressure=header.outlet.p;
  equation
    connect(raw.ports[1],suction.inlet);connect(suction.outlet,pump.inlet);
    connect(pump.outlet,filter.port_a);
    connect(filter.port_b,header.inlet);connect(header.outlet,bypass.inlet);
    connect(bypass.outlet,raw.ports[2]);bypass.command=1;
    connect(header.outlet,branches[1]);connect(header.outlet,branches[2]);
    pump.command=pumpCommand;filter.opening=1/sqrt(noEvent(max(1,filterFactor)));
  end SharedSupply;

  model IsolatingValve
    "Plan H-fix (30 Nov 2026): actuated isolating valve, no reverse flow, for the recirculation discharge"
    parameter Real nominalFlow(unit="kg/s")=.08;
    parameter Real nominalDrop(unit="Pa")=500;
    input Real command(unit="1");
    Modelica.Fluid.Interfaces.FluidPort_a port_a(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b port_b(redeclare package Medium=Medium);
    Modelica.Fluid.Valves.ValveIncompressible valve(redeclare package Medium=Medium,
      m_flow_nominal=nominalFlow,dp_nominal=nominalDrop,checkValve=true,allowFlowReversal=false);
    CPSProcess.Actuator drive(tau=.05,rate=20) "fast-acting shut-off (plan H-fix v5)";
    output Real massFlow=valve.port_a.m_flow;
  equation
    connect(port_a,valve.port_a);connect(valve.port_b,port_b);
    drive.command=command;valve.opening=drive.position;
  end IsolatingValve;

  partial model PreparationLineHardware
    "Physical preparation/transfer network and public instruments, without a controller"
    parameter Boolean isolatingRecirculation=false
      "Plan H-fix: isolating valve between the circulation pipe and mix2 (false = pre-revision plant)"
      annotation(Evaluate=true);
    parameter Boolean useSuction=false;
    parameter Boolean usePortMomentum=false;
    parameter Real suctionLength(unit="m")=.15;
    replaceable model PumpModel = Pump;
    replaceable model PipeModel = MeteredPipe "Feed/transfer metered pipes; default is the original";
    Modelica.Fluid.Interfaces.FluidPort_a waterIn(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_a stockIn(redeclare package Medium=Medium);
    Modelica.Blocks.Interfaces.RealInput dischargeEnabled;
    Inventory mix1(nPorts=3,initialMass=.5,crossArea=.015,height=1);
    Inventory mix2(nPorts=4,initialMass=.5,crossArea=.015,height=1);
    PumpModel recirculation(nominalVolumeFlow=.00008,shutoffHead=.6);
    OptionalSuction suction(enabled=useSuction,length=suctionLength,
      initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      useExtensiveStates=true);
    HoldPipe circulation(length=.5,diameter=.012,initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.a_v_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    HoldPipe equalizer(length=.3,diameter=.012,initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.a_v_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    PipeModel waterFeed(nominalFlow=.08,modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.av_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    PipeModel stockFeed(nominalFlow=.08,modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.av_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    PipeModel toReactor(modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.av_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    PipeModel toBuffer(modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.av_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    PipeModel toReceiver(initialOutletPressure=100000+9.81*(1/.05-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.av_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    Inventory reactor(nPorts=2,initialMass=1,crossArea=.03,height=1);
    Inventory buffer(nPorts=2,initialMass=1,crossArea=.03,height=.8);
    Inventory receiver(nPorts=1,initialMass=1,crossArea=.05,height=1);
    IsolatingValve recirculationIsolation(command=recirculation.command) if isolatingRecirculation;
    // Public instrument dynamics. Evaluator truth does not set procedure state.
    output Real measuredMixMass(start=1.58,fixed=true);
    output Real measuredReactorMass(start=1,fixed=true);
    output Real measuredBufferMass(start=1,fixed=true);
    output Real measuredFraction1(start=0,fixed=true,nominal=1e-6);
    output Real measuredFraction2(start=0,fixed=true,nominal=1e-6);
    output Real mixingMass=mix1.mass+mix2.mass+recirculation.mass+circulation.mass+equalizer.mass+suction.mass;
    output Real mass=mixingMass+waterFeed.mass+stockFeed.mass+toReactor.mass+toBuffer.mass+toReceiver.mass+reactor.mass+buffer.mass+receiver.mass;
    output Real tracerMass=mix1.tracerMass+mix2.tracerMass+recirculation.tracerMass+circulation.tracerMass+equalizer.tracerMass+waterFeed.tracerMass+stockFeed.tracerMass+toReactor.tracerMass+toBuffer.tracerMass+toReceiver.tracerMass+reactor.tracerMass+buffer.tracerMass+receiver.tracerMass+suction.tracerMass;
    output Real energy=mix1.energy+mix2.energy+recirculation.energy+circulation.energy+equalizer.energy+waterFeed.energy+stockFeed.energy+toReactor.energy+toBuffer.energy+toReceiver.energy+reactor.energy+buffer.energy+receiver.energy+suction.energy;
    output Real work=recirculation.work;
    output Real mechanicalExchange=mix1.mechanicalExchange+mix2.mechanicalExchange+circulation.mechanicalExchange+equalizer.mechanicalExchange+waterFeed.mechanicalExchange+stockFeed.mechanicalExchange+toReactor.mechanicalExchange+toBuffer.mechanicalExchange+toReceiver.mechanicalExchange+reactor.mechanicalExchange+buffer.mechanicalExchange+receiver.mechanicalExchange+suction.mechanicalExchange;
  equation
    connect(waterIn,waterFeed.inlet);connect(waterFeed.outlet,mix1.ports[1]);
    connect(stockIn,stockFeed.inlet);connect(stockFeed.outlet,mix2.ports[1]);
    connect(mix1.ports[2],suction.inlet);connect(suction.outlet,recirculation.inlet);
    connect(recirculation.outlet,circulation.inlet);
    if isolatingRecirculation then
      connect(circulation.outlet,recirculationIsolation.port_a);connect(recirculationIsolation.port_b,mix2.ports[2]);
    else
      connect(circulation.outlet,mix2.ports[2]);
    end if;
    connect(mix2.ports[3],equalizer.inlet);connect(equalizer.outlet,mix1.ports[3]);
    connect(mix2.ports[4],toReactor.inlet);connect(toReactor.outlet,reactor.ports[1]);
    connect(reactor.ports[2],toBuffer.inlet);connect(toBuffer.outlet,buffer.ports[1]);
    connect(buffer.ports[2],toReceiver.inlet);connect(toReceiver.outlet,receiver.ports[1]);
    der(measuredMixMass)=(mixingMass-measuredMixMass)/.2;
    der(measuredReactorMass)=(reactor.mass-measuredReactorMass)/.2;
    der(measuredBufferMass)=(buffer.mass-measuredBufferMass)/.2;
    der(measuredFraction1)=(mix1.fraction-measuredFraction1)/.5;
    der(measuredFraction2)=(mix2.fraction-measuredFraction2)/.5;
  end PreparationLineHardware;

  model PreparationLine
    "Original cold commissioning controller retained over unchanged reusable hardware"
    extends PreparationLineHardware;
    parameter Real batchTarget(unit="kg")=20;
    parameter Real stockShare=.3;
    parameter Real startDelay(unit="s")=2;
    output Integer phase(start=0,fixed=true) "0 wait,1 water,2 stock,3 mix,4 transfer,5 held heel";
    discrete Real mixedAt(start=0,fixed=true);
  equation
    waterFeed.command=if phase==1 then 1 else 0;
    stockFeed.command=if phase==2 then 1 else 0;
    recirculation.command=if phase>=1 and phase<=3 and measuredMixMass>4 then 1 else 0;
    toReactor.command=if phase==4 then 1 else 0;
    toBuffer.command=if phase>=4 and measuredReactorMass>2 and measuredBufferMass<10 then 1 else 0;
    toReceiver.command=if phase>=4 and measuredBufferMass>2 and dischargeEnabled>.5 then 1 else 0;
  algorithm
    when time>=startDelay then phase:=1;
    elsewhen phase==1 and measuredMixMass>=batchTarget*(1-stockShare) then phase:=2;
    elsewhen phase==2 and measuredMixMass>=batchTarget then phase:=3;mixedAt:=time;
    elsewhen phase==3 and time>=mixedAt+120 and abs(measuredFraction1-measuredFraction2)<3e-8 then phase:=4;
    elsewhen phase==4 and measuredMixMass<1.8 then phase:=5;
    end when;
  end PreparationLine;

  model ColdReference
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    SharedSupply water(initialMass=150,area=.2),stock(initialMass=100,area=.15,initialFraction=2e-6);
    PreparationLine A,B(batchTarget=18,stockShare=.6,startDelay=42);
    output Real totalMass=water.mass+stock.mass+A.mass+B.mass;
    output Real totalTracer=water.tracerMass+stock.tracerMass+A.tracerMass+B.tracerMass;
    output Real totalEnergy=water.energy+stock.energy+A.energy+B.energy;
    output Real totalWork=water.work+stock.work+A.work+B.work;
    output Real totalMechanical=water.mechanicalExchange+stock.mechanicalExchange+A.mechanicalExchange+B.mechanicalExchange;
  equation
    connect(water.branches[1],A.waterIn);connect(water.branches[2],B.waterIn);
    connect(stock.branches[1],A.stockIn);connect(stock.branches[2],B.stockIn);
    water.pumpCommand=if time>=1 then .8 else 0;stock.pumpCommand=if time>=1 then .8 else 0;
    water.filterFactor=1;stock.filterFactor=1;A.dischargeEnabled=1;B.dischargeEnabled=1;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=900,Tolerance=1e-9));
  end ColdReference;

  model ConservativeColdReference
    extends ColdReference(
      water(redeclare model PumpModel=CPSWetPump.Pump),
      stock(redeclare model PumpModel=CPSWetPump.Pump),
      A(redeclare model PumpModel=CPSWetPump.Pump),
      B(redeclare model PumpModel=CPSWetPump.Pump));
  end ConservativeColdReference;

  model SuctionColdReference
    extends ConservativeColdReference(water(useSuction=true),stock(useSuction=true),A(useSuction=true),B(useSuction=true));
  end SuctionColdReference;
  model MomentumColdReference
    extends SuctionColdReference(water(usePortMomentum=true),stock(usePortMomentum=true),A(usePortMomentum=true),B(usePortMomentum=true));
  end MomentumColdReference;
end CPSWetProduction;
