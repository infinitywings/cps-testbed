within ;
package CPSFiniteFeed "Finite accepted-buffer hydraulics coupled to the admitted dosing port"
  package Carrier = CPSDosingConservative.Carrier;

  model Source
    "Gravity-fed accepted stock; valve and downstream pipe retain their own dynamics"
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=303.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    parameter Real initialMass(unit="kg")=20;
    parameter Real initialFraction=0.6e-6;
    parameter Real initialTemperature(unit="K")=303.15;
    parameter Real initialDensity(unit="kg/m3")=Carrier.density(Carrier.setState_pTX(100000,initialTemperature));
    Modelica.Blocks.Interfaces.RealInput command;
    Modelica.Blocks.Interfaces.RealInput receivingPressure(unit="Pa");
    Modelica.Fluid.Vessels.OpenTank stock(redeclare package Medium=Carrier,
      crossArea=.05,height=1.2,level_start=initialMass/(initialDensity*.05),nPorts=1,
      T_start=initialTemperature,
      m(stateSelect=StateSelect.always,start=initialMass,nominal=20),
      level(stateSelect=StateSelect.never),medium(T(stateSelect=StateSelect.always)),
      portsData={Modelica.Fluid.Vessels.BaseClasses.VesselPortsData(diameter=.008,height=.02)});
    Modelica.Fluid.Valves.ValveIncompressible valve(redeclare package Medium=Carrier,
      m_flow_nominal=.02,dp_nominal=4000,checkValve=true,allowFlowReversal=false);
    CPSProcess.Actuator drive(tau=.20,rate=5);
    Modelica.Fluid.Pipes.DynamicPipe hose(redeclare package Medium=Carrier,
      length=1,diameter=.008,height_ab=-.4,roughness=2.5e-5,
      nNodes=1,modelStructure=Modelica.Fluid.Types.ModelStructure.a_vb,
      ms(each stateSelect=StateSelect.always,
        each start=initialDensity*Modelica.Constants.pi*.008^2/4,each nominal=.05),
      momentumDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,m_flow_start=0,
      p_a_start=100000+initialDensity*9.81*(initialMass/(initialDensity*.05)-.02),
      p_b_start=100000+initialDensity*9.81*(initialMass/(initialDensity*.05)-.02+.4),
      T_start=initialTemperature);
    Modelica.Fluid.Valves.ValveIncompressible outletCheck(redeclare package Medium=Carrier,
      m_flow_nominal=.02,dp_nominal=200,checkValve=true,allowFlowReversal=false);
    Modelica.Fluid.Sources.Boundary_pT receiver(redeclare package Medium=Carrier,
      nPorts=1,use_p_in=true,T=303.15);
    Real stockTracer(unit="kg",start=initialMass*initialFraction,nominal=1e-5,stateSelect=StateSelect.always);
    Real hoseTracer(unit="kg",start=.05*initialFraction,nominal=1e-8,stateSelect=StateSelect.always);
    output Real storedMass(unit="kg")=stock.m+sum(hose.ms);
    output Real storedTracer(unit="kg")=stockTracer+hoseTracer;
    output Real storedEnergy(unit="J")=stock.U+sum(hose.Us);
    output Real stockMass(unit="kg")=stock.m;
    output Real stockLevel(unit="m")=stock.level;
    output Real hoseMass(unit="kg")=sum(hose.ms);
    output Real valvePosition=drive.position;
    output Real outletFlow(unit="kg/s")=outletCheck.port_a.m_flow;
    output Real outletEnthalpy(unit="J/kg")=noEvent(actualStream(outletCheck.port_b.h_outflow));
    output Real outletFraction=hoseTracer/sum(hose.ms);
    output Real outletMass(unit="kg",start=0,fixed=true);
    output Real outletTracer(unit="kg",start=0,fixed=true,nominal=1e-5);
    output Real outletEnergy(unit="J",start=0,fixed=true,nominal=1e6);
    output Real mechanicalExchange(unit="J",start=0,fixed=true,nominal=1000);
  equation
    connect(stock.ports[1],valve.port_a);connect(valve.port_b,hose.port_a);
    connect(hose.port_b,outletCheck.port_a);connect(outletCheck.port_b,receiver.ports[1]);
    drive.command=command;valve.opening=drive.position;outletCheck.opening=1;
    receiver.p_in=receivingPressure;
    der(stockTracer)=-valve.port_a.m_flow*stockTracer/stock.m;
    der(hoseTracer)=valve.port_a.m_flow*stockTracer/stock.m-outletFlow*outletFraction;
    der(outletMass)=outletFlow;
    der(outletTracer)=outletFlow*outletFraction;
    der(outletEnergy)=outletFlow*outletEnthalpy;
    der(mechanicalExchange)=stock.Wb_flow+sum(stock.ports_E_flow)+sum(hose.Wb_flows);
  initial equation
    stockTracer=initialFraction*stock.m;
    hoseTracer=initialFraction*sum(hose.ms);
  end Source;

  model Lane
    Source source;
    CPSLiquidPorts.Lane dosing;
    Modelica.Blocks.Interfaces.RealInput sourceCommand;
    Modelica.Blocks.Interfaces.RealInput dosingCommand;
    output Real interfacePressureError(unit="Pa")=source.receiver.ports[1].p-dosing.receivingInletPressure;
    output Real interfaceFlowError(unit="kg/s")=source.outletFlow+dosing.hydraulic.upstream.ports[1].m_flow;
    output Real interfaceEnthalpyError(unit="J/kg")=source.outletEnthalpy-dosing.receivingInletEnthalpy;
  equation
    source.command=sourceCommand;
    source.receivingPressure=dosing.receivingInletPressure;
    dosing.valveCommand=dosingCommand;
    dosing.incomingRate=source.outletFlow;
    dosing.incomingEnthalpy=source.outletEnthalpy;
    dosing.incomingFraction=source.outletFraction;
  end Lane;

  model Dual
    Lane A(source(initialFraction=.6e-6),dosing(initialFraction=.6e-6));
    Lane B(source(initialFraction=1.2e-6),dosing(initialFraction=1.2e-6));
    Modelica.Blocks.Interfaces.RealInput sourceA,sourceB,commandA,commandB;
  equation
    A.sourceCommand=sourceA;B.sourceCommand=sourceB;
    A.dosingCommand=commandA;B.dosingCommand=commandB;
    annotation(uses(Modelica(version="4.1.0")),experiment(Tolerance=1e-9));
  end Dual;
end CPSFiniteFeed;
