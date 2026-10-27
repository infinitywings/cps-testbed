within ;
package CPSFiniteFeedV3 "Cold hydrostatic source-pipe initialization at receiving pressure"
  model Source
    parameter Real initialReceiverMass(unit="kg")=10;
    parameter Real initialReceiverPressure(unit="Pa")=100000+initialDensity*9.81*(initialReceiverMass/(initialDensity*.03)-.02);
    extends CPSFiniteFeedV2.Source(hose(
      p_a_start=initialReceiverPressure-initialDensity*9.81*.4,
      p_b_start=initialReceiverPressure));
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
end CPSFiniteFeedV3;
