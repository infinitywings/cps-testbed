within ;
model CPSLiquidPortReference "Observable caloric property-grid fixture"
  package Carrier = CPSLiquidPorts.Carrier;
  parameter Integer nT=5,nP=3;
  parameter Real temperatures[nT]={293.15,298.15,303.15,308.15,313.15};
  parameter Real pressures[nP]={100000,103000,106000};
  // Runtime inputs keep all comparison quantities observable in CSV. They are
  // zero in this fixed-grid simulation; no dosing hydraulic equation changes.
  Modelica.Blocks.Interfaces.RealInput temperatureShift(start=0);
  Modelica.Blocks.Interfaces.RealInput pressureShift(start=0);
  output Real actualT[nT],actualP[nP];
  output Real upstreamH[nT,nP],receiverH[nT,nP],IF97H[nT,nP];
  output Real mappedT[nT,nP],roundtripH[nT,nP];
  output Real receiverDensity[nT,nP],IF97Density[nT,nP];
equation
  for i in 1:nT loop
    actualT[i]=temperatures[i]+temperatureShift;
    for j in 1:nP loop
      upstreamH[i,j]=CPSProcess.Water.specificEnthalpy(
        CPSProcess.Water.setState_pTX(actualP[j],actualT[i]));
      receiverH[i,j]=Carrier.specificEnthalpy(Carrier.setState_pTX(actualP[j],actualT[i]));
      IF97H[i,j]=Modelica.Media.Water.StandardWater.specificEnthalpy(
        Modelica.Media.Water.StandardWater.setState_pTX(actualP[j],actualT[i]));
      mappedT[i,j]=Carrier.temperature(Carrier.setState_phX(actualP[j],upstreamH[i,j]));
      roundtripH[i,j]=Carrier.specificEnthalpy(Carrier.setState_pTX(actualP[j],mappedT[i,j]));
      receiverDensity[i,j]=Carrier.density(Carrier.setState_pTX(actualP[j],actualT[i]));
      IF97Density[i,j]=Modelica.Media.Water.StandardWater.density(
        Modelica.Media.Water.StandardWater.setState_pTX(actualP[j],actualT[i]));
    end for;
  end for;
  for j in 1:nP loop
    actualP[j]=pressures[j]+pressureShift;
  end for;
  annotation(uses(Modelica(version="4.1.0")),experiment(Tolerance=1e-9));
end CPSLiquidPortReference;
