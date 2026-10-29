within ;
package CPSWetDiagnostics "Source-matched cuts for locating whole-graph startup failure"
  package Medium = CPSWetMaterial.Medium;

  model InventoryRest
    CPSWetProduction.Inventory inventory(nPorts=1,initialMass=.5,crossArea=.015,height=1);
    output Real totalMass=inventory.mass,totalTracer=inventory.tracerMass,totalEnergy=inventory.energy;
    output Real totalMechanical=inventory.mechanicalExchange,totalWork=0;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-9));
  end InventoryRest;

  model SourceWater
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    CPSWetProduction.SharedSupply source(redeclare model PumpModel=CPSWetPump.Pump);
    CPSWetProduction.MeteredPipe feed[2](each nominalFlow=.08);
    CPSWetProduction.Inventory receiver[2](each nPorts=1,each initialMass=.5,each crossArea=.015,each height=1);
    output Real totalMass=source.mass+sum(feed.mass)+sum(receiver.mass);
    output Real totalTracer=source.tracerMass+sum(feed.tracerMass)+sum(receiver.tracerMass);
    output Real totalEnergy=source.energy+sum(feed.energy)+sum(receiver.energy);
    output Real totalMechanical=source.mechanicalExchange+sum(feed.mechanicalExchange)+sum(receiver.mechanicalExchange);
    output Real totalWork=source.work;
  equation
    source.pumpCommand=if time>=1 then .8 else 0;source.filterFactor=1;
    for i in 1:2 loop
      connect(source.branches[i],feed[i].inlet);connect(feed[i].outlet,receiver[i].ports[1]);
      feed[i].command=if time>=2+8*(i-1) then 1 else 0;
    end for;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-9));
  end SourceWater;

  model SourceStock
    extends SourceWater(source(initialMass=100,area=.15,initialFraction=2e-6));
  end SourceStock;

  model MixRest
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    parameter Boolean useSuction=false;
    parameter Boolean usePortMomentum=false;
    CPSWetProduction.Inventory mix1(nPorts=2,initialMass=.5,crossArea=.015,height=1);
    CPSWetProduction.Inventory mix2(nPorts=2,initialMass=.5,crossArea=.015,height=1);
    CPSWetPump.Pump recirculation(nominalVolumeFlow=.00008,shutoffHead=.6);
    CPSWetProduction.OptionalSuction suction(enabled=useSuction,length=.15,
      initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      useExtensiveStates=true);
    CPSWetProduction.HoldPipe circulation(length=.5,diameter=.012,
      initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.a_v_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    CPSWetProduction.HoldPipe equalizer(length=.3,diameter=.012,
      initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      modelStructure=if usePortMomentum then Modelica.Fluid.Types.ModelStructure.a_v_b else Modelica.Fluid.Types.ModelStructure.av_vb);
    output Real totalMass=mix1.mass+mix2.mass+recirculation.mass+circulation.mass+equalizer.mass+suction.mass;
    output Real totalTracer=mix1.tracerMass+mix2.tracerMass+recirculation.tracerMass+circulation.tracerMass+equalizer.tracerMass+suction.tracerMass;
    output Real totalEnergy=mix1.energy+mix2.energy+recirculation.energy+circulation.energy+equalizer.energy+suction.energy;
    output Real totalMechanical=mix1.mechanicalExchange+mix2.mechanicalExchange+circulation.mechanicalExchange+equalizer.mechanicalExchange+suction.mechanicalExchange;
    output Real totalWork=recirculation.work;
  equation
    connect(mix1.ports[1],suction.inlet);connect(suction.outlet,recirculation.inlet);
    connect(recirculation.outlet,circulation.inlet);
    connect(circulation.outlet,mix2.ports[1]);connect(mix2.ports[2],equalizer.inlet);
    connect(equalizer.outlet,mix1.ports[2]);recirculation.command=0;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-9));
  end MixRest;

  model TransferRest
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    CPSWetProduction.Inventory source(nPorts=1,initialMass=.5,crossArea=.015,height=1);
    CPSWetProduction.Inventory reactor(nPorts=2,initialMass=1,crossArea=.03,height=1);
    CPSWetProduction.Inventory buffer(nPorts=2,initialMass=1,crossArea=.03,height=.8);
    CPSWetProduction.Inventory receiver(nPorts=1,initialMass=1,crossArea=.05,height=1);
    CPSWetProduction.MeteredPipe toReactor,toBuffer;
    CPSWetProduction.MeteredPipe toReceiver(initialOutletPressure=100000+9.81*(1/.05-Medium.density(Medium.setState_pTX(100000,298.15))*.005));
    output Real totalMass=source.mass+reactor.mass+buffer.mass+receiver.mass+toReactor.mass+toBuffer.mass+toReceiver.mass;
    output Real totalTracer=source.tracerMass+reactor.tracerMass+buffer.tracerMass+receiver.tracerMass+toReactor.tracerMass+toBuffer.tracerMass+toReceiver.tracerMass;
    output Real totalEnergy=source.energy+reactor.energy+buffer.energy+receiver.energy+toReactor.energy+toBuffer.energy+toReceiver.energy;
    output Real totalMechanical=source.mechanicalExchange+reactor.mechanicalExchange+buffer.mechanicalExchange+receiver.mechanicalExchange+toReactor.mechanicalExchange+toBuffer.mechanicalExchange+toReceiver.mechanicalExchange;
    output Real totalWork=0;
  equation
    connect(source.ports[1],toReactor.inlet);connect(toReactor.outlet,reactor.ports[1]);
    connect(reactor.ports[2],toBuffer.inlet);connect(toBuffer.outlet,buffer.ports[1]);
    connect(buffer.ports[2],toReceiver.inlet);connect(toReceiver.outlet,receiver.ports[1]);
    toReactor.command=0;toBuffer.command=0;toReceiver.command=0;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-9));
  end TransferRest;

  model MixSuction
    extends MixRest(useSuction=true);
  end MixSuction;
  model SourceWaterSuction
    extends SourceWater(source(useSuction=true));
  end SourceWaterSuction;
  model SourceStockSuction
    extends SourceStock(source(useSuction=true));
  end SourceStockSuction;
  model MixPortMomentum
    extends MixRest(useSuction=true,usePortMomentum=true);
  end MixPortMomentum;
  model SourceWaterPortMomentum
    extends SourceWater(source(useSuction=true,usePortMomentum=true),feed(each modelStructure=Modelica.Fluid.Types.ModelStructure.av_b));
  end SourceWaterPortMomentum;
  model SourceStockPortMomentum
    extends SourceStock(source(useSuction=true,usePortMomentum=true),feed(each modelStructure=Modelica.Fluid.Types.ModelStructure.av_b));
  end SourceStockPortMomentum;
  model SourceWaterTopology
    extends SourceWater(source(useSuction=true,header(modelStructure=Modelica.Fluid.Types.ModelStructure.a_vb)));
  end SourceWaterTopology;
  model SourceStockTopology
    extends SourceStock(source(useSuction=true,header(modelStructure=Modelica.Fluid.Types.ModelStructure.a_vb)));
  end SourceStockTopology;
  model SourceWaterReturnMomentum
    extends SourceWater(source(useSuction=true,
      header(modelStructure=Modelica.Fluid.Types.ModelStructure.a_vb),
      bypass(modelStructure=Modelica.Fluid.Types.ModelStructure.av_b,
        check(port_a(p(start=100000+9.81*(150/.2-Medium.density(Medium.setState_pTX(100000,298.15))*.005)))))));
  end SourceWaterReturnMomentum;
  model SourceStockReturnMomentum
    extends SourceStock(source(useSuction=true,
      header(modelStructure=Modelica.Fluid.Types.ModelStructure.a_vb),
      bypass(modelStructure=Modelica.Fluid.Types.ModelStructure.av_b,
        check(port_a(p(start=100000+9.81*(100/.15-Medium.density(Medium.setState_pTX(100000,298.15))*.005)))))));
  end SourceStockReturnMomentum;
  model SourceWaterNativeStates
    extends SourceWaterReturnMomentum(source(useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceWaterNativeStates;
  model SourceStockNativeStates
    extends SourceStockReturnMomentum(source(useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceStockNativeStates;
  model SourceWaterLibraryStates
    extends SourceWater(source(useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceWaterLibraryStates;
  model SourceStockLibraryStates
    extends SourceStock(source(useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceStockLibraryStates;
  model SourceWaterSuctionStates
    extends SourceWaterSuction(source(useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceWaterSuctionStates;
  model SourceStockSuctionStates
    extends SourceStockSuction(source(useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceStockSuctionStates;
  model SourceWaterBuildings
    extends SourceWater(source(redeclare model PumpModel=CPSWetBuildings.Pump,useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceWaterBuildings;
  model SourceStockBuildings
    extends SourceStock(source(redeclare model PumpModel=CPSWetBuildings.Pump,useExtensiveStates=false),
      feed(each useExtensiveStates=false),receiver(each useExtensiveStates=false));
  end SourceStockBuildings;
  model SourceWaterBuildingsSuction
    extends SourceWaterBuildings(source(useSuction=true));
  end SourceWaterBuildingsSuction;
  model SourceStockBuildingsSuction
    extends SourceStockBuildings(source(useSuction=true));
  end SourceStockBuildingsSuction;
  model SourceWaterBuildingsOpenBypass
    extends SourceWaterBuildingsSuction(source(bypass(drive(initialPosition=1))));
  end SourceWaterBuildingsOpenBypass;
  model SourceWaterBuildingsFreeDischarge
    extends SourceWaterBuildingsSuction(source(
      pump(dischargeCheck(checkValve=false,allowFlowReversal=true)),
      filter(allowFlowReversal=true)));
  end SourceWaterBuildingsFreeDischarge;
  model SourceWaterBuildingsPortRe
    extends SourceWaterBuildingsSuction(source(raw(stock(use_Re=true))),receiver(each stock(use_Re=true)));
  end SourceWaterBuildingsPortRe;
  model SourceStockBuildingsPortRe
    extends SourceStockBuildingsSuction(source(raw(stock(use_Re=true))),receiver(each stock(use_Re=true)));
  end SourceStockBuildingsPortRe;
  model SourceWaterBuildingsEquilibrated
    extends SourceWaterBuildingsPortRe(feed(each solveEquilibriumInitial=true));
  end SourceWaterBuildingsEquilibrated;
  model SourceStockBuildingsEquilibrated
    extends SourceStockBuildingsPortRe(feed(each solveEquilibriumInitial=true));
  end SourceStockBuildingsEquilibrated;
  model SourceWaterBuildingsPTEquilibrated
    extends SourceWaterBuildingsEquilibrated(source(redeclare model PumpModel=CPSWetBuildings.PTPump));
  end SourceWaterBuildingsPTEquilibrated;
  model SourceStockBuildingsPTEquilibrated
    extends SourceStockBuildingsEquilibrated(source(redeclare model PumpModel=CPSWetBuildings.PTPump));
  end SourceStockBuildingsPTEquilibrated;
  model LoopIdleHardware
    "Diagnostic cut of the exact six v15 mixer-loop stocks; unused ports are sealed"
    replaceable model PumpModel=CPSWetBuildings.Pump;
    CPSWetProduction.Inventory mix1(nPorts=3,initialMass=.5,crossArea=.015,height=1,
      useExtensiveStates=false,stock(use_Re=true));
    CPSWetProduction.Inventory mix2(nPorts=4,initialMass=.5,crossArea=.015,height=1,
      useExtensiveStates=false,stock(use_Re=true));
    PumpModel recirculation(nominalVolumeFlow=.00008,shutoffHead=.6);
    CPSWetProduction.OptionalSuction suction(enabled=true,length=.15,useExtensiveStates=false,
      initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005));
    CPSWetProduction.HoldPipe circulation(length=.5,diameter=.012,useExtensiveStates=false,
      initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      modelStructure=Modelica.Fluid.Types.ModelStructure.av_b);
    CPSWetProduction.HoldPipe equalizer(length=.3,diameter=.012,useExtensiveStates=false,
      initialPressure=100000+9.81*(.5/.015-Medium.density(Medium.setState_pTX(100000,298.15))*.005),
      modelStructure=Modelica.Fluid.Types.ModelStructure.a_v_b);
  equation
    connect(mix1.ports[2],suction.inlet);connect(suction.outlet,recirculation.inlet);
    connect(recirculation.outlet,circulation.inlet);connect(circulation.outlet,mix2.ports[2]);
    connect(mix2.ports[3],equalizer.inlet);connect(equalizer.outlet,mix1.ports[3]);
    recirculation.command=0;
  end LoopIdleHardware;

  model TransferIdleHardware
    "Diagnostic cut only: original mixer-zone2 and closed transfer chain, not a second production mixer"
    CPSWetProduction.Inventory mix2(nPorts=4,initialMass=.5,crossArea=.015,height=1,
      useExtensiveStates=false,stock(use_Re=true));
    CPSWetProduction.Inventory reactor(nPorts=2,initialMass=1,crossArea=.03,height=1,
      useExtensiveStates=false,stock(use_Re=true));
    CPSWetProduction.Inventory buffer(nPorts=2,initialMass=1,crossArea=.03,height=.8,
      useExtensiveStates=false,stock(use_Re=true));
    CPSWetProduction.Inventory receiver(nPorts=1,initialMass=1,crossArea=.05,height=1,
      useExtensiveStates=false,stock(use_Re=true));
    CPSWetProduction.MeteredPipe toReactor(useExtensiveStates=false,solveEquilibriumInitial=true);
    CPSWetProduction.MeteredPipe toBuffer(useExtensiveStates=false,solveEquilibriumInitial=true);
    CPSWetProduction.MeteredPipe toReceiver(useExtensiveStates=false,solveEquilibriumInitial=true,
      initialOutletPressure=100000+9.81*(1/.05-Medium.density(Medium.setState_pTX(100000,298.15))*.005));
  equation
    connect(mix2.ports[4],toReactor.inlet);connect(toReactor.outlet,reactor.ports[1]);
    connect(reactor.ports[2],toBuffer.inlet);connect(toBuffer.outlet,buffer.ports[1]);
    connect(buffer.ports[2],toReceiver.inlet);connect(toReceiver.outlet,receiver.ports[1]);
    toReactor.command=0;toBuffer.command=0;toReceiver.command=0;
  end TransferIdleHardware;

  model LoopBuildingsIdle
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    LoopIdleHardware line;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-9));
  end LoopBuildingsIdle;

  model LoopBuildingsPTIdle
    extends LoopBuildingsIdle(line(redeclare model PumpModel=CPSWetBuildings.PTPump));
  end LoopBuildingsPTIdle;

  model TransferBuildingsIdle
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    TransferIdleHardware line;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-9));
  end TransferBuildingsIdle;

  model LineBuildingsIdle
    "Full v15 preparation-line hardware at rest; source boundaries cannot transfer through closed valves"
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    CPSWetBuildings.PreparationLine line(startDelay=1000);
    Modelica.Fluid.Sources.Boundary_pT waterBoundary(redeclare package Medium=Medium,
      nPorts=1,T=298.15,p=100000+9.81*(150/.2-Medium.density(Medium.setState_pTX(100000,298.15))*.005),C={0});
    Modelica.Fluid.Sources.Boundary_pT stockBoundary(redeclare package Medium=Medium,
      nPorts=1,T=298.15,p=100000+9.81*(100/.15-Medium.density(Medium.setState_pTX(100000,298.15))*.005),C={2e-6});
    output Real totalMass=line.mass,totalTracer=line.tracerMass,totalEnergy=line.energy;
    output Real totalMechanical=line.mechanicalExchange,totalWork=line.work;
  equation
    connect(waterBoundary.ports[1],line.waterIn);connect(stockBoundary.ports[1],line.stockIn);
    line.dischargeEnabled=1;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-9));
  end LineBuildingsIdle;
  model LineBuildingsPTIdle
    extends LineBuildingsIdle(line(redeclare model PumpModel=CPSWetBuildings.PTPump));
  end LineBuildingsPTIdle;
end CPSWetDiagnostics;
