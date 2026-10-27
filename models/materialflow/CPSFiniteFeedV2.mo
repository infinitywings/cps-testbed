within ;
package CPSFiniteFeedV2 "Compressible endpoint states avoid inverse closed-valve causality"
  model Source
    extends CPSFiniteFeed.Source(hose(nNodes=2,
      modelStructure=Modelica.Fluid.Types.ModelStructure.av_vb));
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
end CPSFiniteFeedV2;
