within ;
package CPSDosingConservative "Conservative extensive mass states with passive-tracer advection"
  package Carrier
    extends Modelica.Media.CompressibleLiquids.LinearWater_pT_Ambient;
  end Carrier;

  model Lane
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=303.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Real initialBufferMass(unit="kg")=10;
    parameter Real initialFraction=0.6e-6;
    parameter Real initialTemperature(unit="K")=303.15;
    parameter Real initialDensity(unit="kg/m3")=Carrier.density(Carrier.setState_pTX(100000,initialTemperature));
    Modelica.Blocks.Interfaces.RealInput valveCommand;
    Modelica.Blocks.Interfaces.RealInput incomingRate(unit="kg/s");
    Modelica.Blocks.Interfaces.RealInput incomingTemperature(unit="K");
    Modelica.Blocks.Interfaces.RealInput incomingFraction;
    Modelica.Fluid.Sources.MassFlowSource_T upstream(redeclare package Medium=Carrier,
      nPorts=1,use_m_flow_in=true,use_T_in=true);
    Modelica.Fluid.Vessels.OpenTank buffer(redeclare package Medium=Carrier,
      crossArea=.03,height=.8,level_start=initialBufferMass/(initialDensity*.03),nPorts=2,
      T_start=initialTemperature,
      m(stateSelect=StateSelect.always,start=initialBufferMass,nominal=10),
      level(stateSelect=StateSelect.never),medium(T(stateSelect=StateSelect.always)),
      portsData={Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.008,height=.02),
                 Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.008,height=.02)});
    Modelica.Fluid.Pipes.DynamicPipe hose(redeclare package Medium=Carrier,
      length=.3,diameter=.008,roughness=2.5e-5,allowFlowReversal=true,
      nNodes=1,modelStructure=Modelica.Fluid.Types.ModelStructure.a_vb,
      ms(each stateSelect=StateSelect.always,each start=initialDensity*Modelica.Constants.pi*.008^2/4*.3,each nominal=.02),
      momentumDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,m_flow_start=0,
      p_a_start=100000+initialDensity*9.81*(initialBufferMass/(initialDensity*.03)-.02),
      p_b_start=100000+initialDensity*9.81*(initialBufferMass/(initialDensity*.03)-.02),
      T_start=initialTemperature);
    Modelica.Fluid.Valves.ValveIncompressible feed(redeclare package Medium=Carrier,
      m_flow_nominal=.027,dp_nominal=3000,checkValve=true,allowFlowReversal=false);
    CPSProcess.Actuator drive(tau=.10,rate=5);
    Modelica.Fluid.Vessels.OpenTank cup(redeclare package Medium=Carrier,
      crossArea=.0001,height=.15,level_start=.005,nPorts=2,
      T_start=initialTemperature,
      m(stateSelect=StateSelect.always,start=.0005,nominal=.001),
      level(stateSelect=StateSelect.never),medium(T(stateSelect=StateSelect.always)),
      portsData={Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.006,height=.001),
                 Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.006,height=.003)});
    Modelica.Fluid.Valves.ValveIncompressible nozzle(redeclare package Medium=Carrier,
      m_flow_nominal=.025,dp_nominal=500,checkValve=true,allowFlowReversal=false);
    Modelica.Fluid.Sources.Boundary_pT ambient(redeclare package Medium=Carrier,
      nPorts=1,p=100000,T=303.15);
    Real bufferTracer(unit="kg",start=initialFraction*initialBufferMass,nominal=1e-6,stateSelect=StateSelect.always);
    Real hoseTracer(unit="kg",start=initialFraction*.015,nominal=1e-8,stateSelect=StateSelect.always);
    Real cupTracer(unit="kg",start=initialFraction*.0005,nominal=1e-9,stateSelect=StateSelect.always);
    Real bufferFraction,hoseFraction,cupFraction;
    Real bufferToHoseTracer(unit="kg/s"),hoseToCupTracer(unit="kg/s"),outletTracerRate(unit="kg/s");
    output Real bufferMass(unit="kg");
    output Real hoseMass(unit="kg");
    output Real cupMass(unit="kg");
    output Real storedMass(unit="kg");
    output Real storedTracer(unit="kg");
    output Real storedEnergy(unit="J");
    output Real valvePosition;
    output Real nozzleFlow(unit="kg/s");
    output Real nozzleFraction;
    output Real nozzleEnthalpy(unit="J/kg");
    output Real nozzleDensity(unit="kg/m3");
    output Real outletMass(unit="kg",start=0,fixed=true);
    output Real outletTracer(unit="kg",start=0,fixed=true,nominal=1e-6);
    output Real outletEnergy(unit="J",start=0,fixed=true,nominal=1e5);
    output Real inletMass(unit="kg",start=0,fixed=true);
    output Real inletTracer(unit="kg",start=0,fixed=true,nominal=1e-6);
    output Real inletEnergy(unit="J",start=0,fixed=true,nominal=1e5);
    output Real mechanicalExchange(unit="J",start=0,fixed=true,nominal=100);
  equation
    upstream.m_flow_in=incomingRate;upstream.T_in=incomingTemperature;
    connect(upstream.ports[1],buffer.ports[1]);
    connect(buffer.ports[2],hose.port_a);
    connect(hose.port_b,feed.port_a);connect(feed.port_b,cup.ports[1]);
    connect(cup.ports[2],nozzle.port_a);connect(nozzle.port_b,ambient.ports[1]);
    drive.command=valveCommand;feed.opening=drive.position;nozzle.opening=1;
    bufferMass=buffer.m;hoseMass=sum(hose.ms);cupMass=cup.m;
    storedMass=buffer.m+sum(hose.ms)+cup.m;
    bufferFraction=bufferTracer/buffer.m;hoseFraction=hoseTracer/sum(hose.ms);cupFraction=cupTracer/cup.m;
    bufferToHoseTracer=noEvent(if hose.port_a.m_flow>=0 then hose.port_a.m_flow*bufferFraction else hose.port_a.m_flow*hoseFraction);
    hoseToCupTracer=noEvent(if feed.port_a.m_flow>=0 then feed.port_a.m_flow*hoseFraction else feed.port_a.m_flow*cupFraction);
    outletTracerRate=noEvent(if nozzleFlow>=0 then nozzleFlow*cupFraction else 0);
    der(bufferTracer)=incomingRate*incomingFraction-bufferToHoseTracer;
    der(hoseTracer)=bufferToHoseTracer-hoseToCupTracer;
    der(cupTracer)=hoseToCupTracer-outletTracerRate;
    storedTracer=bufferTracer+hoseTracer+cupTracer;
    storedEnergy=buffer.U+sum(hose.Us)+cup.U;
    valvePosition=drive.position;nozzleFlow=nozzle.port_a.m_flow;
    nozzleFraction=cupFraction;
    nozzleEnthalpy=noEvent(actualStream(nozzle.port_b.h_outflow));
    nozzleDensity=Carrier.density(Carrier.setState_phX(100000,nozzleEnthalpy));
    der(outletMass)=nozzleFlow;
    der(outletTracer)=outletTracerRate;
    der(outletEnergy)=nozzleFlow*nozzleEnthalpy;
    der(inletMass)=-upstream.ports[1].m_flow;
    der(inletTracer)=incomingRate*incomingFraction;
    der(inletEnergy)=-upstream.ports[1].m_flow*actualStream(upstream.ports[1].h_outflow);
    der(mechanicalExchange)=buffer.Wb_flow+sum(buffer.ports_E_flow)+cup.Wb_flow+sum(cup.ports_E_flow)+sum(hose.Wb_flows);
    annotation(experiment(Tolerance=1e-9));
  initial equation
    bufferTracer=initialFraction*buffer.m;
    hoseTracer=initialFraction*sum(hose.ms);
    cupTracer=initialFraction*cup.m;
  end Lane;

  model Dual
    Lane A(initialFraction=.6e-6),B(initialFraction=1.2e-6);
    Modelica.Blocks.Interfaces.RealInput commandA,commandB;
    Modelica.Blocks.Interfaces.RealInput inflowA,inflowB;
    Modelica.Blocks.Interfaces.RealInput temperatureA,temperatureB;
    Modelica.Blocks.Interfaces.RealInput fractionA,fractionB;
  equation
    A.valveCommand=commandA;B.valveCommand=commandB;
    A.incomingRate=inflowA;B.incomingRate=inflowB;
    A.incomingTemperature=temperatureA;B.incomingTemperature=temperatureB;
    A.incomingFraction=fractionA;B.incomingFraction=fractionB;
    annotation(experiment(Tolerance=1e-9));
  end Dual;
end CPSDosingConservative;
