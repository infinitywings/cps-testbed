within ;
package CPSWetThermal "Jacketed reactors on finite hot/cold utility circuits over the adopted smooth-check line hydraulics"
  model JacketedLine
    "CPSNativeLine.CommandedLine with its reactor heat port exposed as a line connector; nothing else changed"
    extends CPSNativeLine.CommandedLine;
    Modelica.Thermal.HeatTransfer.Interfaces.HeatPort_a reactorHeat;
  equation
    connect(reactorHeat,reactor.heatPort);
  end JacketedLine;

  model ProductionLine
    "JacketedLine plus a metered bottom drain from the reactor to a finite per-line waste tank (CIP rinse route).
     The drain has its own local protection: closed while the waste tank is high or the reactor is at its low switch."
    extends JacketedLine(reactor(nPorts=3));
    input Real wasteCommand "Reactor -> waste drain";
    PipeModel toWaste(initialOutletPressure=100000+9.81*(.5/.05-CPSWetProduction.Medium.density(
        CPSWetProduction.Medium.setState_pTX(100000,298.15))*.005),
      useExtensiveStates=false,solveEquilibriumInitial=true);
    CPSWetProduction.Inventory waste(nPorts=1,initialMass=.5,crossArea=.05,height=1,useExtensiveStates=false,stock(use_Re=true))
      "Finite rinse/waste receiver, 50 L; floor one 0.4 m drain drop below the reactor";
    output Boolean wasteHigh=waste.level>.85;
    output Real effectiveWaste=if enableProtection and (wasteHigh or reactor.level<.015) then 0 else wasteCommand;
  equation
    connect(reactor.ports[3],toWaste.inlet);connect(toWaste.outlet,waste.ports[1]);
    toWaste.command=effectiveWaste;
  end ProductionLine;

  model ThermalLineInput
    "CPSWetSmoothCheck.FeedLineInput hydraulics plus the legacy CPSProcess.ThermalCircuit hot and cold utilities.
     Each reactor heat port is the exposed load of one hot and one cold jacket branch (metal wall + wetted contact).
     Utility water is a separate closed medium; heat is indirect only."
    parameter Integer nLines(min=1,max=2)=1;
    parameter Real jacketHeight(unit="m")=.8 "Declared jacket height on the 1 m reactor shell (design value, not supplier data)";
    parameter Real reactorInitialMass(unit="kg")=1 "Gate fixture: pre-charged reactor inventory";
    parameter Real reactorInitialTemperature(unit="K")=298.15;
    // Declared revision after C2 v1 (the 0.4 m drop let the free surfaces equalize with 16 kg in the reactor): the mixing
    // deck stands 1.0 m above the reactor floor, 0.15 m above its 0.85 m high-level switch, so gravity delivers the batch.
    parameter Real transferDrop(unit="m")=1.0 "Mix-tank floor above reactor floor";
    parameter Real transferLength(unit="m")=1.1 "mix -> reactor pipe length (horizontal run about 0.46 m)";
    parameter Integer nExtra=0 "Extra per-line commands appended after the jacket valves (ProductionLineInput: 1)";
    replaceable model LineModel=JacketedLine constrainedby JacketedLine;
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    CPSWetProduction.SharedSupply water(redeclare model PumpModel=CPSWetSmoothCheck.PTPump,
      redeclare model PipeModel=CPSWetSmoothCheck.MeteredPipe,
      initialMass=150,area=.2,useSuction=true,useExtensiveStates=false,raw(stock(use_Re=true)));
    CPSWetProduction.SharedSupply stock(redeclare model PumpModel=CPSWetSmoothCheck.PTPump,
      redeclare model PipeModel=CPSWetSmoothCheck.MeteredPipe,
      initialMass=100,area=.15,initialFraction=2e-6,useSuction=true,useExtensiveStates=false,raw(stock(use_Re=true)));
    LineModel line[nLines](redeclare each model PumpModel=CPSWetSmoothCheck.PTPump,
      redeclare each model PipeModel=CPSWetSmoothCheck.MeteredPipe,
      each reactor(initialMass=reactorInitialMass,initialTemperature=reactorInitialTemperature),
      each measuredReactorMass(start=reactorInitialMass),
      each toReactor(rise=-transferDrop,retained(length=transferLength)));
    // Legacy utilities: hot 40 kg / 75 C / 9 kW, cold 30 kg / 20 C / 3 kW. Declared revision after B1 v3 (IF97 p,h states
    // conserved utility water only to ~3e-7 relative): the legacy constant-property CPSProcess.Water with temperature states
    // (the library's IncompressibleCircuitNetwork form); utility thermal expansion and pressure acoustics are omitted.
    CPSProcess.ThermalCircuit hot(exposeLoads=true,redeclare package UtilityWater=CPSProcess.Water,
      reservoir(medium(h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always))),
      jackets(each medium(p(stateSelect=StateSelect.never),h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always))));
    CPSProcess.ThermalCircuit cold(exposeLoads=true,reservoirMass=30,initialTemperature=293.15,maximumPower=3000,heatSign=-1,
      redeclare package UtilityWater=CPSProcess.Water,
      reservoir(medium(h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always))),
      jackets(each medium(p(stateSelect=StateSelect.never),h(stateSelect=StateSelect.never),T(stateSelect=StateSelect.always))));
    // Unused utility branches: their exposed load side needs a defined temperature; wetted fraction 0 keeps the heat at 0.
    Modelica.Thermal.HeatTransfer.Sources.FixedTemperature idleHot[3](each T=298.15),idleCold[3](each T=298.15);
    // Commands: 2 supply pumps, 6 per line, then hot source/pump, cold source/pump, then hot and cold jacket valves per line.
    input Real requested[2+6*nLines+4+2*nLines+nExtra*nLines](each start=0);
    input Real requestedEpoch(start=0);
    input Boolean commitRequest(start=false);
    CPSNativeLine.CommandLatch latch(n=2+6*nLines+4+2*nLines+nExtra*nLines);
    output Real consumedEpoch=latch.consumedEpoch,consumedAt=latch.consumedAt;
    output Real applied[2+6*nLines+4+2*nLines+nExtra*nLines]=latch.applied;
    output Real rejectedCommits=latch.rejectedCommits;
    output Real reactorTemperature[nLines]=line.reactor.temperature;
    output Real measuredReactorTemperature[nLines](each start=reactorInitialTemperature,each fixed=true)
      "Public 1 s first-order temperature instrument";
    output Real jacketWetted[nLines]={min(1,max(0,line[i].reactor.level/jacketHeight)) for i in 1:nLines};
  protected
    parameter Integer u=2+6*nLines "Offset of the utility commands";
  equation
    latch.requested=requested;latch.requestedEpoch=requestedEpoch;latch.commit=commitRequest;
    water.filterFactor=1;stock.filterFactor=1;
    water.pumpCommand=latch.applied[1];stock.pumpCommand=latch.applied[2];
    hot.sourceCommand=latch.applied[u+1];hot.pumpCommand=latch.applied[u+2];
    cold.sourceCommand=latch.applied[u+3];cold.pumpCommand=latch.applied[u+4];
    for i in 1:nLines loop
      connect(water.branches[i],line[i].waterIn);connect(stock.branches[i],line[i].stockIn);
      line[i].command=latch.applied[3+6*(i-1):8+6*(i-1)];
      connect(hot.loadPort[i],line[i].reactorHeat);connect(cold.loadPort[i],line[i].reactorHeat);
      hot.branchCommand[i]=latch.applied[u+4+2*i-1];cold.branchCommand[i]=latch.applied[u+4+2*i];
      hot.wettedFraction[i]=jacketWetted[i];cold.wettedFraction[i]=jacketWetted[i];
      der(measuredReactorTemperature[i])=(line[i].reactor.temperature-measuredReactorTemperature[i])/1;
    end for;
    for k in nLines+1:3 loop
      // Unused third utility branch (and second when one line): valve shut, no load wetted.
      hot.branchCommand[k]=0;cold.branchCommand[k]=0;hot.wettedFraction[k]=0;cold.wettedFraction[k]=0;
      connect(hot.loadPort[k],idleHot[k].port);connect(cold.loadPort[k],idleCold[k].port);
    end for;
    hot.loadTemperature=fill(298.15,3);cold.loadTemperature=fill(298.15,3);
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=600,Tolerance=1e-9));
  end ThermalLineInput;

  model DualThermalLineInput
    "Both lines jacketed on the same hot/cold utilities"
    extends ThermalLineInput(nLines=2);
  end DualThermalLineInput;

  model ProductionLineInput
    "Thermal line(s) with the CIP drain-to-waste route; command layout = ThermalLineInput plus one to_waste per line"
    extends ThermalLineInput(nExtra=1,redeclare model LineModel=ProductionLine);
  equation
    for i in 1:nLines loop
      line[i].wasteCommand=latch.applied[2+6*nLines+4+2*nLines+i];
    end for;
  end ProductionLineInput;

  model DualProductionLineInput
    extends ProductionLineInput(nLines=2);
  end DualProductionLineInput;

  model FillingLine
    "ProductionLine plus two gravity dosing heads (lanes A and B) on the product receiver (plan F1). Each head is a
     dosing valve, a retained hose dropping fillDrop and a smooth check, open to the package (atmosphere). A package's
     contents are the integrated transfer of its head over its fill window. Local protection: a head is closed while
     the receiver is at its low switch."
    extends ProductionLine(receiver(nPorts=3));
    parameter Real fillDrop(unit="m")=.6 "Receiver floor above the nozzle outlet (elevated product receiver, gravity filler)";
    parameter Real fillFlow(unit="kg/s")=.02 "Dosing valve nominal flow at 4 kPa; about 0.03 kg/s at the working head";
    input Real fillCommandA "Lane A dosing valve";
    input Real fillCommandB "Lane B dosing valve";
    PipeModel fillA(nominalFlow=fillFlow,rise=-fillDrop,retained(length=fillDrop+.1),initialOutletPressure=100000,
      useExtensiveStates=false,solveEquilibriumInitial=true);
    PipeModel fillB(nominalFlow=fillFlow,rise=-fillDrop,retained(length=fillDrop+.1),initialOutletPressure=100000,
      useExtensiveStates=false,solveEquilibriumInitial=true);
    Modelica.Fluid.Sources.Boundary_pT nozzle[2](redeclare each package Medium=CPSWetProduction.Medium,
      each p=100000,each T=298.15,each C={0},each nPorts=1) "Open nozzles discharging into the package below";
    output Boolean receiverLow=receiver.level<.015;
    output Real effectiveFillA=if enableProtection and receiverLow then 0 else fillCommandA;
    output Real effectiveFillB=if enableProtection and receiverLow then 0 else fillCommandB;
    output Real measuredReceiverMass(start=1,fixed=true) "Public receiver load cell, 0.2 s first order";
    output Real productDensity=receiver.stock.medium.d;
  equation
    connect(receiver.ports[2],fillA.inlet);connect(fillA.outlet,nozzle[1].ports[1]);
    connect(receiver.ports[3],fillB.inlet);connect(fillB.outlet,nozzle[2].ports[1]);
    fillA.command=effectiveFillA;fillB.command=effectiveFillB;
    der(measuredReceiverMass)=(receiver.mass-measuredReceiverMass)/.2;
  end FillingLine;

  model FillingLineInput
    "Production line(s) with two dosing heads each; command layout = ProductionLineInput plus fill_a per line, then fill_b per line"
    extends ProductionLineInput(nExtra=3,redeclare model LineModel=FillingLine);
  equation
    for i in 1:nLines loop
      line[i].fillCommandA=latch.applied[2+6*nLines+4+2*nLines+nLines+i];
      line[i].fillCommandB=latch.applied[2+6*nLines+4+2*nLines+2*nLines+i];
    end for;
  end FillingLineInput;

  model DualFillingLineInput
    extends FillingLineInput(nLines=2);
  end DualFillingLineInput;

  model FillingLineInputSL
    "Declared revision SLM-1 (3 November 2026, after FILL-STIFF): FillingLineInput with steady-state momentum in the short
     unvalved local pipes, i.e. the supply suction and header pipes and the line suction, circulation and equalizer. Their
     mass, trace and energy storage and the medium compliance are kept; only the pipe inertance, which forms the near-undamped
     250 Hz-6.4 kHz acoustic pairs, is removed. Valved metered pipes, dosing heads, instruments and the I/O contract are unchanged."
    extends FillingLineInput(
      water(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
      stock(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
      line(each suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        each circulation(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState)),
        each equalizer(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))));
  end FillingLineInputSL;

  model FillingLineInputSL2
    "Declared revision SLM-1b (3 November 2026, after SLM-1 failed its slow-equivalence admission): steady-state momentum only
     in the suction pipes (water/stock supply and line[1]) and the supply headers. The circulation and equalizer pipes keep their
     inertance, which with the two mixing-tank free surfaces forms the slow (about 0.1 Hz) mix1-mix2 level oscillation that
     SLM-1 removed. Everything else as FillingLineInput."
    extends FillingLineInput(
      water(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
      stock(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
      line(each suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState)))));
  end FillingLineInputSL2;

  model HeatGateInput
    "B1 fixture: single line with a 15 kg reactor charge at 25 C; feeds idle, so only the thermal path acts"
    extends ThermalLineInput(nLines=1,reactorInitialMass=15);
  end HeatGateInput;

  model HeatGateReference
    "Offline fixed programme of the B1 open-loop heat/cool gate"
    HeatGateInput plant;
  equation
    // Supply pumps and line commands idle; utilities: pumps 0.8 from 1 s; heater + hot jacket 5-305 s; chiller + cold jacket from 310 s.
    plant.requested={0,0,0,0,0,0,0,0,
      if time>=5 and time<305 then 1 else 0,if time>=1 then .8 else 0,if time>=310 then 1 else 0,if time>=1 then .8 else 0,
      if time>=5 and time<305 then 1 else 0,if time>=310 then 1 else 0};
    plant.requestedEpoch=if time>=310 then 4 else if time>=305 then 3 else if time>=5 then 2 else if time>=1 then 1 else 0;
    plant.commitRequest=(time>=1 and time<5) or (time>=305 and time<310);
  end HeatGateReference;
end CPSWetThermal;
