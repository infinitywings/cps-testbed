within ;
package CPSFactoryCurveCache
  "Same MSL pump curve with coefficients computed at parameter initialization"
  function cachedQuadraticFlow
    "MSL 4.1.0 quadraticFlow including both linear extrapolation branches"
    extends Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.baseFlow;
    input Real coefficients[3];
    input Modelica.Units.SI.VolumeFlowRate minimumFlow;
    input Modelica.Units.SI.VolumeFlowRate maximumFlow;
    input Modelica.Units.SI.Position minimumHead;
    input Modelica.Units.SI.Position maximumHead;
  algorithm
    if V_flow < minimumFlow then
      head := maximumHead + (V_flow-minimumFlow)*(coefficients[2]+2*coefficients[3]*minimumFlow);
    elseif V_flow > maximumFlow then
      head := minimumHead + (V_flow-maximumFlow)*(coefficients[2]+2*coefficients[3]*maximumFlow);
    else
      head := coefficients[1]+V_flow*(coefficients[2]+V_flow*coefficients[3]);
    end if;
    annotation(Inline=true,smoothOrder=1,Documentation(info="<html><p>Adapted from the installed MSL 4.1.0 Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.quadraticFlow. The matrix solve and monotonicity check move to model parameter initialization; interpolation and linear extrapolation are preserved. This is a computational specialization, not a different head curve. See the existing MSL license and library source provenance.</p></html>"));
  end cachedQuadraticFlow;

  model Factory
    parameter Modelica.Units.SI.VolumeFlowRate supplyNominalFlow[3]={0,.0006,.0014};
    parameter Modelica.Units.SI.Position supplyNominalHead[3]={15,11,0};
    final parameter Real supplyCurveCoefficients[3]=Modelica.Math.Matrices.solve(
      [ones(3),supplyNominalFlow,{supplyNominalFlow[1]^2,supplyNominalFlow[2]^2,supplyNominalFlow[3]^2}],supplyNominalHead)
      annotation(Evaluate=true);
    extends CPSFactorySupplyStorage(supply(pump(
      redeclare function flowCharacteristic=CPSFactoryCurveCache.cachedQuadraticFlow(
        coefficients=supplyCurveCoefficients,
        minimumFlow=min(supplyNominalFlow),maximumFlow=max(supplyNominalFlow),
        minimumHead=min(supplyNominalHead),maximumHead=max(supplyNominalHead)))));
  initial equation
    assert(max(supplyCurveCoefficients[2].+2*supplyCurveCoefficients[3]*supplyNominalFlow)<=-Modelica.Constants.small,
      "Supply pump head curve must decrease with flow",level=AssertionLevel.warning);
  end Factory;

  model QuarterLitre
    extends Factory(supplyPumpVolume=.00025);
  end QuarterLitre;

  model OneLitre
    extends Factory(supplyPumpVolume=.001);
  end OneLitre;

  model CurveEquivalence
    "Dynamic scan of interpolation, both tails and neighborhoods of all knots"
    parameter Real flows[3]={0,.0006,.0014};
    parameter Real heads[3]={15,11,0};
    final parameter Real coefficients[3]=Modelica.Math.Matrices.solve(
      [ones(3),flows,{flows[1]^2,flows[2]^2,flows[3]^2}],heads) annotation(Evaluate=true);
    output Real volumeFlow;
    output Real referenceHead;
    output Real cachedHead;
    output Real difference;
  equation
    volumeFlow=if time<1 then -.002+.002*time
      elseif time<2 then .0014*(time-1)
      elseif time<3 then .0014+10000*(time-2)
      elseif time<4 then -1e-12+2e-12*(time-3)
      elseif time<5 then .0006-1e-12+2e-12*(time-4)
      else .0014-1e-12+2e-12*(time-5);
    referenceHead=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.quadraticFlow(volumeFlow,flows,heads);
    cachedHead=cachedQuadraticFlow(volumeFlow,coefficients,min(flows),max(flows),min(heads),max(heads));
    difference=cachedHead-referenceHead;
    assert(abs(difference)<=1e-9+1e-12*abs(referenceHead),"Cached curve differs from MSL reference");
    annotation(experiment(StopTime=6,Tolerance=1e-10));
  end CurveEquivalence;
  annotation(uses(Modelica(version="4.1.0")));
end CPSFactoryCurveCache;
