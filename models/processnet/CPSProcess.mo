within ;
package CPSProcess "Physical circuits for the coupled process benchmark"
  package Water
    "MSL simple-water equations with declared legacy-compatible engineering constants"
    extends Modelica.Media.Water.ConstantPropertyLiquidWater(
      cp_const=4186,cv_const=4186,d_const=1000);
  end Water;

  model Actuator
    parameter Real initialPosition(unit="1")=0;
    parameter Modelica.Units.SI.Time tau=0.5;
    parameter Real rate(unit="1/s")=1;
    Modelica.Blocks.Interfaces.RealInput command(unit="1");
    Real internalPosition(unit="1",start=initialPosition,fixed=true,stateSelect=StateSelect.always);
    output Real position(unit="1");
  equation
    der(internalPosition)=noEvent(max(-rate,min(rate,(max(0,min(1,command))-internalPosition)/tau)));
    position=noEvent(max(0,min(1,internalPosition)));
  end Actuator;

  model SupplyCircuit
    "Finite open reservoir, pump curve, filter loss and three physical branches"
    inner Modelica.Fluid.System system(
      p_ambient=100000,T_ambient=298.15,m_flow_small=1e-5,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Modelica.Units.SI.Mass initialMass=100;
    parameter Modelica.Units.SI.AbsolutePressure sourcePressure=200000;
    Modelica.Blocks.Interfaces.RealInput inletCommand(start=0);
    Modelica.Blocks.Interfaces.RealInput pumpCommand(start=0.7);
    Modelica.Blocks.Interfaces.RealInput branchCommand[3](each start=0);
    Modelica.Blocks.Interfaces.RealInput filterFactor(start=1);
    Modelica.Fluid.Sources.Boundary_pT source(redeclare package Medium=Water,
      nPorts=1,p=sourcePressure,T=298.15);
    Modelica.Fluid.Valves.ValveIncompressible inlet(redeclare package Medium=Water,
      m_flow_nominal=0.6,dp_nominal=100000,checkValve=true,allowFlowReversal=false);
    Modelica.Fluid.Vessels.OpenTank tank(redeclare package Medium=Water,
      crossArea=0.1,height=1.5,level_start=initialMass/(Water.d_const*tank.crossArea), nPorts=3,
      T_start=298.15,level(stateSelect=StateSelect.always),
      medium(T(stateSelect=StateSelect.always)),massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      portsData={Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.04),
                 Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.04),
                 Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.04)});
    Modelica.Fluid.Machines.PrescribedPump pump(redeclare package Medium=Water,
      N_nominal=1800,use_N_in=true,checkValve=true,allowFlowReversal=false,V=0,
      m_flow_start=.03,T_start=298.15,
      redeclare function flowCharacteristic=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.quadraticFlow(
        V_flow_nominal={0,.0006,.0014},head_nominal={15,11,0}),
      redeclare function efficiencyCharacteristic=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.constantEfficiency(eta_nominal=.65));
    Modelica.Fluid.Valves.ValveIncompressible filter(redeclare package Medium=Water,
      m_flow_nominal=1,dp_nominal=10000,checkValve=true,allowFlowReversal=false);
    Modelica.Fluid.Pipes.StaticPipe header(redeclare package Medium=Water,
      length=3,diameter=.03,roughness=2.5e-5,allowFlowReversal=false);
    Modelica.Fluid.Valves.ValveIncompressible bypass(redeclare package Medium=Water,
      m_flow_nominal=.03,dp_nominal=100000,checkValve=true,allowFlowReversal=false);
    Modelica.Fluid.Valves.ValveIncompressible branch[3](redeclare each package Medium=Water,
      m_flow_nominal={.5,.5,.2},each dp_nominal=80000,each checkValve=true,each allowFlowReversal=false);
    Modelica.Fluid.Pipes.StaticPipe pipe[3](redeclare each package Medium=Water,
      each length=6,each diameter=.02,each roughness=2.5e-5,each allowFlowReversal=false);
    Modelica.Fluid.Sources.Boundary_pT sink[3](redeclare each package Medium=Water,
      each nPorts=1,each p=100000,each T=298.15);
    Actuator inletDrive;
    Actuator pumpDrive(initialPosition=.7,tau=1,rate=.3);
    Actuator valveDrive[3];
    output Modelica.Units.SI.Mass waterMass;
    output Modelica.Units.SI.Energy waterEnergy;
    output Modelica.Units.SI.Length level;
    output Modelica.Units.SI.Pressure pressure;
    output Modelica.Units.SI.Temperature temperature;
    output Modelica.Units.SI.MassFlowRate branchFlow[3];
    output Real valvePosition[3];
    output Real pumpPosition;
    output Modelica.Units.SI.Mass inletMass(start=0,fixed=true);
    output Modelica.Units.SI.Energy inletEnergy(start=0,fixed=true,nominal=1e5);
    output Modelica.Units.SI.Mass deliveredMass[3](each start=0,each fixed=true);
    output Modelica.Units.SI.Energy deliveredEnergy[3](each start=0,each fixed=true,each nominal=1e5);
    output Modelica.Units.SI.Energy pumpWork(start=0,fixed=true,nominal=1e4);
    output Modelica.Units.SI.Energy mechanicalExchange(start=0,fixed=true,nominal=1e3);
  equation
    connect(source.ports[1],inlet.port_a);connect(inlet.port_b,tank.ports[1]);
    connect(tank.ports[2],pump.port_a);connect(pump.port_b,filter.port_a);
    connect(filter.port_b,header.port_a);
    connect(header.port_b,bypass.port_a);connect(bypass.port_b,tank.ports[3]);
    bypass.opening=1;
    inletDrive.command=inletCommand;inlet.opening=inletDrive.position;
    pumpDrive.command=pumpCommand;pump.N_in=pump.N_nominal*pumpDrive.position;
    filter.opening=1/sqrt(noEvent(max(1,filterFactor)));
    for i in 1:3 loop
      connect(header.port_b,branch[i].port_a);connect(branch[i].port_b,pipe[i].port_a);
      connect(pipe[i].port_b,sink[i].ports[1]);
      valveDrive[i].command=branchCommand[i];branch[i].opening=valveDrive[i].position;
      branchFlow[i]=branch[i].port_a.m_flow;valvePosition[i]=valveDrive[i].position;
      der(deliveredMass[i])=branchFlow[i];
      der(deliveredEnergy[i])=-pipe[i].port_b.m_flow*actualStream(pipe[i].port_b.h_outflow);
    end for;
    waterMass=tank.m+pump.m;waterEnergy=tank.U+pump.U;
    level=tank.level;pressure=header.port_b.p-100000;temperature=tank.medium.T;
    pumpPosition=pumpDrive.position;
    der(inletMass)=inlet.port_a.m_flow;
    der(inletEnergy)=inlet.port_a.m_flow*actualStream(inlet.port_a.h_outflow);
    der(pumpWork)=pump.W_total;
    der(mechanicalExchange)=tank.Wb_flow+sum(tank.ports_E_flow);
    annotation(experiment(Tolerance=1e-9));
  end SupplyCircuit;

  model SupplyExperiment
    SupplyCircuit circuit;
  equation
    circuit.inletCommand=if circuit.level<.6 then 1 else 0;
    circuit.pumpCommand=.8;
    circuit.branchCommand={if time>10 then 1 else 0,if time>80 then 1 else 0,0};
    circuit.filterFactor=1;
    annotation(experiment(StopTime=160,Tolerance=1e-8));
  end SupplyExperiment;

  model WetContact
    extends Modelica.Thermal.HeatTransfer.Interfaces.Element1D;
    parameter Modelica.Units.SI.ThermalConductance G=600;
    Modelica.Blocks.Interfaces.RealInput wettedFraction(unit="1");
  equation
    Q_flow=G*noEvent(max(0,min(1,wettedFraction)))*dT;
  end WetContact;

  model ThermalCircuit
    "Closed recirculating utility with three dynamic jackets and metal walls"
    replaceable package UtilityWater=Modelica.Media.Water.StandardWater
      constrainedby Modelica.Media.Interfaces.PartialMedium;
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,
      m_flow_small=1e-5,energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Modelica.Units.SI.Mass reservoirMass=40;
    parameter Modelica.Units.SI.Temperature initialTemperature=348.15;
    parameter Modelica.Units.SI.Power maximumPower=9000;
    parameter Modelica.Units.SI.ThermalConductance pumpReservoirConductance=100
      "Declared pump-casing thermal connection; validate sensitivity, not equipment calibration";
    parameter Real heatSign(unit="1")=1;
    Modelica.Blocks.Interfaces.RealInput sourceCommand(start=0);
    Modelica.Blocks.Interfaces.RealInput pumpCommand(start=.8);
    Modelica.Blocks.Interfaces.RealInput branchCommand[3](each start=0);
    Modelica.Blocks.Interfaces.RealInput loadTemperature[3](each unit="K",each start=298.15);
    Modelica.Blocks.Interfaces.RealInput wettedFraction[3](each start=1);
    Modelica.Fluid.Vessels.OpenTank reservoir(redeclare package Medium=UtilityWater,
      crossArea=.1,height=1.5,level_start=reservoirMass/(UtilityWater.density_pTX(100000,initialTemperature,UtilityWater.X_default)*reservoir.crossArea),
      nPorts=5,T_start=initialTemperature,use_HeatTransfer=true,
      level(stateSelect=StateSelect.always),medium(h(stateSelect=StateSelect.always)),
      massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      portsData=fill(Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.03),5));
    Modelica.Fluid.Machines.PrescribedPump pump(redeclare package Medium=UtilityWater,
      N_nominal=1800,use_N_in=true,checkValve=true,allowFlowReversal=false,V=0,m_flow_start=.03,
      use_HeatTransfer=true,
      p_a_start=100000+system.g*reservoirMass/reservoir.crossArea,
      p_b_start=190000+system.g*reservoirMass/reservoir.crossArea,
      T_start=initialTemperature,
      redeclare function flowCharacteristic=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.quadraticFlow(
        V_flow_nominal={0,.0006,.0014},head_nominal={15,11,0}),
      redeclare function efficiencyCharacteristic=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.constantEfficiency(eta_nominal=.65));
    Modelica.Fluid.Pipes.StaticPipe supply(redeclare package Medium=UtilityWater,length=3,diameter=.03,allowFlowReversal=false);
    Modelica.Fluid.Valves.ValveIncompressible bypass(redeclare package Medium=UtilityWater,
      m_flow_nominal=.03,dp_nominal=100000,checkValve=true,allowFlowReversal=false);
    Modelica.Fluid.Valves.ValveIncompressible valves[3](redeclare each package Medium=UtilityWater,
      m_flow_nominal={.35,.35,.15},each dp_nominal=80000,each checkValve=true,each allowFlowReversal=false);
    Modelica.Fluid.Vessels.ClosedVolume jackets[3](redeclare each package Medium=UtilityWater,
      each V=.0005,each nPorts=2,each use_portsData=false,each use_HeatTransfer=true,
      each T_start=298.15,each p_start=100000+system.g*reservoirMass/reservoir.crossArea,
      each medium(p(stateSelect=StateSelect.always),h(stateSelect=StateSelect.always)),
      each energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    Modelica.Fluid.Pipes.StaticPipe returns[3](redeclare each package Medium=UtilityWater,
      each length=4,each diameter=.02);
    Modelica.Thermal.HeatTransfer.Components.ThermalConductor fluidWall[3](each G=300);
    Modelica.Thermal.HeatTransfer.Components.HeatCapacitor wall[3](each C=5000,
      each T(start=298.15,fixed=true,stateSelect=StateSelect.always));
    WetContact contact[3];
    Modelica.Thermal.HeatTransfer.Sources.PrescribedTemperature loadBoundary[3];
    Modelica.Thermal.HeatTransfer.Sources.PrescribedHeatFlow source;
    Modelica.Thermal.HeatTransfer.Components.ThermalConductor pumpCooling(G=pumpReservoirConductance);
    Modelica.Thermal.HeatTransfer.Components.ThermalConductor ambientLoss(G=4);
    Modelica.Thermal.HeatTransfer.Sources.FixedTemperature ambient(T=298.15);
    Actuator sourceDrive(tau=2,rate=.5);
    Actuator pumpDrive(initialPosition=.8,tau=1,rate=.3);
    Actuator valveDrive[3];
    output Modelica.Units.SI.Mass waterMass;
    output Modelica.Units.SI.Energy storedEnergy;
    output Modelica.Units.SI.Temperature reservoirTemperature;
    output Modelica.Units.SI.Pressure pressure;
    output Modelica.Units.SI.MassFlowRate branchFlow[3];
    output Modelica.Units.SI.HeatFlowRate heatToLoad[3];
    output Modelica.Units.SI.Energy deliveredHeat[3](each start=0,each fixed=true,each nominal=1e5);
    output Modelica.Units.SI.Energy sourceHeat(start=0,fixed=true,nominal=1e5);
    output Modelica.Units.SI.Energy ambientHeat(start=0,fixed=true,nominal=1e4);
    output Modelica.Units.SI.Energy pumpWork(start=0,fixed=true,nominal=1e4);
    output Modelica.Units.SI.Energy mechanicalExchange(start=0,fixed=true,nominal=1e3);
  equation
    connect(reservoir.ports[1],pump.port_a);connect(pump.port_b,supply.port_a);
    connect(supply.port_b,bypass.port_a);connect(bypass.port_b,reservoir.ports[5]);
    bypass.opening=1;pumpDrive.command=pumpCommand;pump.N_in=pump.N_nominal*pumpDrive.position;
    sourceDrive.command=sourceCommand;source.Q_flow=heatSign*maximumPower*sourceDrive.position;
    connect(source.port,reservoir.heatPort);
    connect(pump.heatPort,pumpCooling.port_a);connect(pumpCooling.port_b,reservoir.heatPort);
    connect(reservoir.heatPort,ambientLoss.port_a);connect(ambientLoss.port_b,ambient.port);
    for i in 1:3 loop
      connect(supply.port_b,valves[i].port_a);connect(valves[i].port_b,jackets[i].ports[1]);
      connect(jackets[i].ports[2],returns[i].port_a);connect(returns[i].port_b,reservoir.ports[i+1]);
      connect(jackets[i].heatPort,fluidWall[i].port_a);connect(fluidWall[i].port_b,wall[i].port);
      connect(wall[i].port,contact[i].port_a);connect(contact[i].port_b,loadBoundary[i].port);
      loadBoundary[i].T=loadTemperature[i];contact[i].wettedFraction=wettedFraction[i];
      valveDrive[i].command=branchCommand[i];valves[i].opening=valveDrive[i].position;
      branchFlow[i]=valves[i].port_a.m_flow;heatToLoad[i]=loadBoundary[i].port.Q_flow;
      der(deliveredHeat[i])=heatToLoad[i];
    end for;
    waterMass=reservoir.m+sum(jackets.m);
    storedEnergy=reservoir.U+sum(jackets.U)+sum({wall[i].C*(wall[i].T-273.15) for i in 1:3});
    reservoirTemperature=reservoir.medium.T;pressure=supply.port_b.p-reservoir.ports[1].p;
    der(sourceHeat)=source.Q_flow;der(ambientHeat)=ambientLoss.port_b.Q_flow;der(pumpWork)=pump.W_total;
    der(mechanicalExchange)=reservoir.Wb_flow+sum(reservoir.ports_E_flow);
    annotation(experiment(Tolerance=1e-9));
  end ThermalCircuit;

  model ThermalExperiment
    ThermalCircuit circuit;
  equation
    circuit.sourceCommand=0;
    circuit.pumpCommand=.8;
    circuit.branchCommand={if time>10 then 1 else 0,if time>80 then 1 else 0,0};
    circuit.loadTemperature={298.15,298.15,298.15};
    circuit.wettedFraction={1,1,0};
    annotation(experiment(StopTime=160,Tolerance=1e-8));
  end ThermalExperiment;

  model CircuitNetwork
    "One solver owns all supply/utility states; cumulative outputs define transfers"
    replaceable package UtilityMedium=Modelica.Media.Water.StandardWater
      constrainedby Modelica.Media.Interfaces.PartialMedium;
    SupplyCircuit supply;
    ThermalCircuit hot(redeclare package UtilityWater=UtilityMedium);
    ThermalCircuit cold(redeclare package UtilityWater=UtilityMedium,
      reservoirMass=30,initialTemperature=293.15,maximumPower=3000,heatSign=-1);
    Modelica.Blocks.Interfaces.RealInput waterInlet(start=0),waterPump(start=.7),waterValves[3](each start=0),waterFilterFactor(start=1);
    Modelica.Blocks.Interfaces.RealInput hotSource(start=0),hotPump(start=.8),hotValves[3](each start=0);
    Modelica.Blocks.Interfaces.RealInput coldSource(start=0),coldPump(start=.8),coldValves[3](each start=0);
    Modelica.Blocks.Interfaces.RealInput loadT[3](each unit="K",each start=298.15);
    Modelica.Blocks.Interfaces.RealInput wet[3](each start=0);
    output Modelica.Units.SI.Time clockTime;
    output Real waterMass,waterE,waterLevel,waterP,waterT,waterFlow[3];
    output Real waterCumInM,waterCumInE,waterCumOutM[3],waterCumOutE[3],waterPumpWork,waterMechanical;
    output Real hotM,hotE,hotT,hotP,hotFlow[3],hotHeat[3],hotCumHeat[3],hotSourceHeat,hotAmbientHeat,hotPumpWork,hotMechanical;
    output Real coldM,coldE,coldT,coldP,coldFlow[3],coldHeat[3],coldCumHeat[3],coldSourceHeat,coldAmbientHeat,coldPumpWork,coldMechanical;
  equation
    supply.inletCommand=waterInlet;supply.pumpCommand=waterPump;supply.branchCommand=waterValves;supply.filterFactor=waterFilterFactor;
    hot.sourceCommand=hotSource;hot.pumpCommand=hotPump;hot.branchCommand=hotValves;
    cold.sourceCommand=coldSource;cold.pumpCommand=coldPump;cold.branchCommand=coldValves;
    hot.loadTemperature=loadT;cold.loadTemperature=loadT;hot.wettedFraction=wet;cold.wettedFraction=wet;
    clockTime=time;
    waterMass=supply.waterMass;waterE=supply.waterEnergy;waterLevel=supply.level;waterP=supply.pressure;waterT=supply.temperature;waterFlow=supply.branchFlow;
    waterCumInM=supply.inletMass;waterCumInE=supply.inletEnergy;waterCumOutM=supply.deliveredMass;waterCumOutE=supply.deliveredEnergy;
    waterPumpWork=supply.pumpWork;waterMechanical=supply.mechanicalExchange;
    hotM=hot.waterMass;hotE=hot.storedEnergy;hotT=hot.reservoirTemperature;hotP=hot.pressure;hotFlow=hot.branchFlow;hotHeat=hot.heatToLoad;
    hotCumHeat=hot.deliveredHeat;hotSourceHeat=hot.sourceHeat;hotAmbientHeat=hot.ambientHeat;hotPumpWork=hot.pumpWork;hotMechanical=hot.mechanicalExchange;
    coldM=cold.waterMass;coldE=cold.storedEnergy;coldT=cold.reservoirTemperature;coldP=cold.pressure;coldFlow=cold.branchFlow;coldHeat=cold.heatToLoad;
    coldCumHeat=cold.deliveredHeat;coldSourceHeat=cold.sourceHeat;coldAmbientHeat=cold.ambientHeat;coldPumpWork=cold.pumpWork;coldMechanical=cold.mechanicalExchange;
    annotation(experiment(Tolerance=1e-9));
  end CircuitNetwork;
  model LinearCircuitNetwork
    "Candidate reduced medium; must be compared to the IF97 reference in its operating domain"
    extends CircuitNetwork(redeclare package UtilityMedium=Modelica.Media.CompressibleLiquids.LinearWater_pT_Ambient);
    annotation(experiment(Tolerance=1e-9));
  end LinearCircuitNetwork;
  model IncompressibleCircuitNetwork
    "Candidate liquid-only circuit; pressure acoustics and thermal expansion omitted"
    extends CircuitNetwork(redeclare package UtilityMedium=Water,
      hot(reservoir(medium(h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always))),
          jackets(each medium(p(stateSelect=StateSelect.never),h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always)))),
      cold(reservoir(medium(h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always))),
          jackets(each medium(p(stateSelect=StateSelect.never),h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always)))));
    annotation(experiment(Tolerance=1e-9));
  end IncompressibleCircuitNetwork;
  model IF97EnvelopeNetwork
    "Compiled initialization for the hotter/colder reference characterization"
    extends CircuitNetwork(hot(initialTemperature=355.15),cold(initialTemperature=288.15));
  end IF97EnvelopeNetwork;
  annotation(uses(Modelica(version="4.1.0")));
end CPSProcess;
