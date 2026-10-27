within ;
package CPSWetMaterial "Shared physical material and directly connected wet inventory primitives"
  package Medium
    extends Modelica.Media.CompressibleLiquids.LinearWater_pT_Ambient(
      extraPropertiesNames={"passive_T"}, C_nominal={1e-6});
  end Medium;

  model Tank
    "A finite open inventory with built-in MSL trace advection and a real heat port"
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Integer nPorts(min=1)=2;
    parameter Real initialMass(unit="kg")=5;
    parameter Real initialTemperature(unit="K")=298.15;
    parameter Real initialFraction=0;
    parameter Real crossArea(unit="m2")=.03;
    parameter Real height(unit="m")=1.2;
    parameter Real portHeights[nPorts](each unit="m")=fill(.005,nPorts);
    parameter Real rho0(unit="kg/m3")=Medium.density(Medium.setState_pTX(100000,initialTemperature));
    Modelica.Fluid.Interfaces.FluidPort_a ports[nPorts](redeclare each package Medium=Medium);
    Modelica.Thermal.HeatTransfer.Interfaces.HeatPort_a heatPort;
    Modelica.Fluid.Vessels.OpenTank stock(redeclare package Medium=Medium,
      nPorts=nPorts,crossArea=crossArea,height=height,
      level_start=initialMass/(rho0*crossArea),T_start=initialTemperature,C_start={initialFraction},
      use_HeatTransfer=true,
      m(stateSelect=StateSelect.always,start=initialMass,nominal=20),
      level(stateSelect=StateSelect.never),medium(T(stateSelect=StateSelect.always)),
      portsData={Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.008,height=portHeights[i]) for i in 1:nPorts});
    output Real mass(unit="kg")=stock.m;
    output Real tracerMass(unit="kg")=stock.mC[1];
    output Real energy(unit="J")=stock.U;
    output Real fraction=stock.C[1];
    output Real temperature(unit="K")=stock.medium.T;
    output Real level(unit="m")=stock.level;
    output Real boundaryMass(unit="kg",start=0,fixed=true);
    output Real boundaryTracer(unit="kg",start=0,fixed=true,nominal=1e-5);
    output Real boundaryEnthalpy(unit="J",start=0,fixed=true,nominal=1e6);
    output Real mechanicalExchange(unit="J",start=0,fixed=true,nominal=100);
    output Real heat(unit="J",start=0,fixed=true,nominal=1000);
  equation
    connect(ports,stock.ports);connect(heatPort,stock.heatPort);
    der(boundaryMass)=sum(stock.ports.m_flow);
    der(boundaryTracer)=sum({stock.ports[i].m_flow*actualStream(stock.ports[i].C_outflow[1]) for i in 1:nPorts});
    der(boundaryEnthalpy)=sum({stock.ports[i].m_flow*actualStream(stock.ports[i].h_outflow) for i in 1:nPorts});
    der(mechanicalExchange)=stock.Wb_flow+sum(stock.ports_E_flow);
    der(heat)=stock.heatPort.Q_flow;
  end Tank;

  model ValvedPipe
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Real initialTemperature(unit="K")=298.15;
    parameter Real initialFraction=0;
    parameter Real inletPressureStart(unit="Pa")=97600;
    parameter Real outletPressureStart(unit="Pa")=101600;
    parameter Real rho0(unit="kg/m3")=Medium.density(Medium.setState_pTX(100000,initialTemperature));
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Blocks.Interfaces.RealInput command;
    Modelica.Fluid.Valves.ValveIncompressible valve(redeclare package Medium=Medium,
      m_flow_nominal=.02,dp_nominal=4000,checkValve=true,allowFlowReversal=false);
    CPSProcess.Actuator drive(tau=.2,rate=5);
    Modelica.Fluid.Pipes.DynamicPipe pipe(redeclare package Medium=Medium,
      length=1,diameter=.008,height_ab=-.4,nNodes=2,
      modelStructure=Modelica.Fluid.Types.ModelStructure.av_vb,
      ms(each stateSelect=StateSelect.always,each start=rho0*Modelica.Constants.pi*.008^2/4/2,each nominal=.025),
      momentumDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,m_flow_start=0,
      T_start=initialTemperature,C_start={initialFraction},
      p_a_start=inletPressureStart,p_b_start=outletPressureStart);
    Modelica.Fluid.Valves.ValveIncompressible check(redeclare package Medium=Medium,
      m_flow_nominal=.02,dp_nominal=200,checkValve=true,allowFlowReversal=false);
    output Real mass(unit="kg")=sum(pipe.ms);
    output Real tracerMass(unit="kg")=sum(pipe.mCs[:,1]);
    output Real energy(unit="J")=sum(pipe.Us);
    output Real mechanicalExchange(unit="J",start=0,fixed=true,nominal=100);
    output Real outletFlow(unit="kg/s")=check.port_a.m_flow;
  equation
    connect(inlet,valve.port_a);connect(valve.port_b,pipe.port_a);
    connect(pipe.port_b,check.port_a);connect(check.port_b,outlet);
    drive.command=command;valve.opening=drive.position;check.opening=1;
    der(mechanicalExchange)=sum(pipe.Wb_flows);
  end ValvedPipe;

  model TransferReference
    Tank source(nPorts=1,initialMass=20,crossArea=.05,initialTemperature=303.15,initialFraction=2e-6);
    Tank receiver(nPorts=1,initialMass=5,initialTemperature=298.15,initialFraction=0);
    parameter Real receiverPressure=100000+Medium.density(Medium.setState_pTX(100000,298.15))*9.81*(5/(Medium.density(Medium.setState_pTX(100000,298.15))*.03)-.005);
    ValvedPipe transfer(inletPressureStart=receiverPressure-transfer.rho0*9.81*.4,outletPressureStart=receiverPressure);
    Modelica.Thermal.HeatTransfer.Sources.PrescribedHeatFlow heater;
    output Real totalMass=source.mass+receiver.mass+transfer.mass;
    output Real totalTracer=source.tracerMass+receiver.tracerMass+transfer.tracerMass;
    output Real totalEnergy=source.energy+receiver.energy+transfer.energy;
    output Real totalMechanical=source.mechanicalExchange+receiver.mechanicalExchange+transfer.mechanicalExchange;
    output Real totalHeat=source.heat+receiver.heat;
  equation
    connect(source.ports[1],transfer.inlet);connect(transfer.outlet,receiver.ports[1]);
    connect(heater.port,receiver.heatPort);
    transfer.command=if time>=2 and time<20 then 1 else 0;
    heater.Q_flow=if time>=5 and time<15 then 100 else 0;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=60,Tolerance=1e-10));
  end TransferReference;

  model PropertyReference
    Modelica.Blocks.Interfaces.RealInput shiftT;
    Modelica.Blocks.Interfaces.RealInput shiftP;
    parameter Real temperatures[6]={293.15,303.15,313.15,328.15,333.15,338.15};
    parameter Real pressures[3]={97000,100000,108000};
    output Real density[6,3],enthalpy[6,3],baseDensity[6,3],baseEnthalpy[6,3],IF97Density[6,3],IF97Enthalpy[6,3];
  equation
    for i in 1:6 loop
      for j in 1:3 loop
        density[i,j]=Medium.density(Medium.setState_pTX(pressures[j]+shiftP,temperatures[i]+shiftT));
        enthalpy[i,j]=Medium.specificEnthalpy(Medium.setState_pTX(pressures[j]+shiftP,temperatures[i]+shiftT));
        baseDensity[i,j]=Modelica.Media.CompressibleLiquids.LinearWater_pT_Ambient.density(Modelica.Media.CompressibleLiquids.LinearWater_pT_Ambient.setState_pTX(pressures[j]+shiftP,temperatures[i]+shiftT));
        baseEnthalpy[i,j]=Modelica.Media.CompressibleLiquids.LinearWater_pT_Ambient.specificEnthalpy(Modelica.Media.CompressibleLiquids.LinearWater_pT_Ambient.setState_pTX(pressures[j]+shiftP,temperatures[i]+shiftT));
        IF97Density[i,j]=Modelica.Media.Water.StandardWater.density(Modelica.Media.Water.StandardWater.setState_pTX(pressures[j]+shiftP,temperatures[i]+shiftT));
        IF97Enthalpy[i,j]=Modelica.Media.Water.StandardWater.specificEnthalpy(Modelica.Media.Water.StandardWater.setState_pTX(pressures[j]+shiftP,temperatures[i]+shiftT));
      end for;
    end for;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=.1,Tolerance=1e-10));
  end PropertyReference;
end CPSWetMaterial;
