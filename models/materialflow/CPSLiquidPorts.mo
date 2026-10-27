within ;
package CPSLiquidPorts "Exact specific-enthalpy boundary for conservative dosing"
  package Carrier = CPSDosingConservative.Carrier;

  model Lane
    "Same admitted hydraulic model; incoming enthalpy inverted at actual port pressure"
    parameter Real initialBufferMass(unit="kg")=10;
    parameter Real initialFraction=0.6e-6;
    parameter Real initialTemperature(unit="K")=303.15;
    Modelica.Blocks.Interfaces.RealInput valveCommand;
    Modelica.Blocks.Interfaces.RealInput incomingRate(unit="kg/s");
    Modelica.Blocks.Interfaces.RealInput incomingEnthalpy(unit="J/kg");
    Modelica.Blocks.Interfaces.RealInput incomingFraction;
    CPSDosingConservative.Lane hydraulic(
      initialBufferMass=initialBufferMass,initialFraction=initialFraction,
      initialTemperature=initialTemperature);
    output Real mappedInletTemperature(unit="K");
    output Real receivingInletPressure(unit="Pa")=hydraulic.upstream.ports[1].p;
    output Real receivingInletEnthalpy(unit="J/kg")=actualStream(hydraulic.upstream.ports[1].h_outflow);
    output Real bufferMass(unit="kg")=hydraulic.bufferMass;
    output Real hoseMass(unit="kg")=hydraulic.hoseMass;
    output Real cupMass(unit="kg")=hydraulic.cupMass;
    output Real storedMass(unit="kg")=hydraulic.storedMass;
    output Real storedTracer(unit="kg")=hydraulic.storedTracer;
    output Real storedEnergy(unit="J")=hydraulic.storedEnergy;
    output Real valvePosition=hydraulic.valvePosition;
    output Real nozzleFlow(unit="kg/s")=hydraulic.nozzleFlow;
    output Real nozzleFraction=hydraulic.nozzleFraction;
    output Real nozzleEnthalpy(unit="J/kg")=hydraulic.nozzleEnthalpy;
    output Real nozzleDensity(unit="kg/m3")=hydraulic.nozzleDensity;
    output Real outletMass(unit="kg")=hydraulic.outletMass;
    output Real outletTracer(unit="kg")=hydraulic.outletTracer;
    output Real outletEnergy(unit="J")=hydraulic.outletEnergy;
    output Real inletMass(unit="kg")=hydraulic.inletMass;
    output Real inletTracer(unit="kg")=hydraulic.inletTracer;
    output Real inletEnergy(unit="J")=hydraulic.inletEnergy;
    output Real mechanicalExchange(unit="J")=hydraulic.mechanicalExchange;
  equation
    // Inverting at ambient pressure would lose the pressure contribution when
    // the real inlet lies below the buffer surface. No heat/gauge correction is
    // invented: the existing source transports the supplied enthalpy itself.
    mappedInletTemperature=Carrier.temperature(
      Carrier.setState_phX(receivingInletPressure,incomingEnthalpy));
    hydraulic.valveCommand=valveCommand;
    hydraulic.incomingRate=incomingRate;
    hydraulic.incomingTemperature=mappedInletTemperature;
    hydraulic.incomingFraction=incomingFraction;
  end Lane;

  model Dual
    Lane A(initialFraction=0.6e-6),B(initialFraction=1.2e-6);
    Modelica.Blocks.Interfaces.RealInput commandA,commandB;
    Modelica.Blocks.Interfaces.RealInput inflowA,inflowB;
    Modelica.Blocks.Interfaces.RealInput enthalpyA,enthalpyB;
    Modelica.Blocks.Interfaces.RealInput fractionA,fractionB;
  equation
    A.valveCommand=commandA;B.valveCommand=commandB;
    A.incomingRate=inflowA;B.incomingRate=inflowB;
    A.incomingEnthalpy=enthalpyA;B.incomingEnthalpy=enthalpyB;
    A.incomingFraction=fractionA;B.incomingFraction=fractionB;
    annotation(uses(Modelica(version="4.1.0")),experiment(Tolerance=1e-9));
  end Dual;

  model CaloricReference
    "Coordinate comparison, not an upstream process or recovered-stock qualification"
    parameter Integer nT=5,nP=3;
    parameter Real temperatures[nT]={293.15,298.15,303.15,308.15,313.15};
    parameter Real pressures[nP]={100000,103000,106000};
    output Real upstreamH[nT,nP],receiverH[nT,nP],IF97H[nT,nP];
    output Real mappedT[nT,nP],roundtripH[nT,nP];
    output Real receiverDensity[nT,nP],IF97Density[nT,nP];
  equation
    for i in 1:nT loop
      for j in 1:nP loop
        upstreamH[i,j]=CPSProcess.Water.specificEnthalpy(
          CPSProcess.Water.setState_pTX(pressures[j],temperatures[i]));
        receiverH[i,j]=Carrier.specificEnthalpy(
          Carrier.setState_pTX(pressures[j],temperatures[i]));
        IF97H[i,j]=Modelica.Media.Water.StandardWater.specificEnthalpy(
          Modelica.Media.Water.StandardWater.setState_pTX(pressures[j],temperatures[i]));
        mappedT[i,j]=Carrier.temperature(Carrier.setState_phX(pressures[j],upstreamH[i,j]));
        roundtripH[i,j]=Carrier.specificEnthalpy(Carrier.setState_pTX(pressures[j],mappedT[i,j]));
        receiverDensity[i,j]=Carrier.density(Carrier.setState_pTX(pressures[j],temperatures[i]));
        IF97Density[i,j]=Modelica.Media.Water.StandardWater.density(
          Modelica.Media.Water.StandardWater.setState_pTX(pressures[j],temperatures[i]));
      end for;
    end for;
    annotation(uses(Modelica(version="4.1.0")),experiment(Tolerance=1e-9));
  end CaloricReference;
end CPSLiquidPorts;
