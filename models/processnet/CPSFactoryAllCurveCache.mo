within ;
package CPSFactoryAllCurveCache
  "Cache fixed coefficients for every existing pump without changing its curve"
  model Factory
    parameter Modelica.Units.SI.VolumeFlowRate productNominalFlow[3]={0,.00002,.00006};
    parameter Modelica.Units.SI.Position productNominalHead[3]={15,12,0};
    final parameter Real productCurveCoefficients[3]=Modelica.Math.Matrices.solve(
      [ones(3),productNominalFlow,{productNominalFlow[1]^2,productNominalFlow[2]^2,productNominalFlow[3]^2}],productNominalHead)
      annotation(Evaluate=true);
    extends CPSFactoryCurveCache.Factory(
      hot(pump(redeclare function flowCharacteristic=CPSFactoryCurveCache.cachedQuadraticFlow(
        coefficients=supplyCurveCoefficients,
        minimumFlow=min(supplyNominalFlow),maximumFlow=max(supplyNominalFlow),
        minimumHead=min(supplyNominalHead),maximumHead=max(supplyNominalHead)))),
      cold(pump(redeclare function flowCharacteristic=CPSFactoryCurveCache.cachedQuadraticFlow(
        coefficients=supplyCurveCoefficients,
        minimumFlow=min(supplyNominalFlow),maximumFlow=max(supplyNominalFlow),
        minimumHead=min(supplyNominalHead),maximumHead=max(supplyNominalHead)))),
      concentration(productPump(redeclare function flowCharacteristic=CPSFactoryCurveCache.cachedQuadraticFlow(
        coefficients=productCurveCoefficients,
        minimumFlow=min(productNominalFlow),maximumFlow=max(productNominalFlow),
        minimumHead=min(productNominalHead),maximumHead=max(productNominalHead)))));
  initial equation
    assert(max(productCurveCoefficients[2].+2*productCurveCoefficients[3]*productNominalFlow)<=-Modelica.Constants.small,
      "Product pump head curve must decrease with flow",level=AssertionLevel.warning);
  end Factory;

  model QuarterLitre
    extends Factory(supplyPumpVolume=.00025);
  end QuarterLitre;

  model OneLitre
    extends Factory(supplyPumpVolume=.001);
  end OneLitre;

  model CurveProbe
    "Reference scan with neighborhoods tied to the actual curve knots"
    parameter Real flows[3]={0,.0006,.0014};
    parameter Real heads[3]={15,11,0};
    final parameter Real coefficients[3]=Modelica.Math.Matrices.solve(
      [ones(3),flows,{flows[1]^2,flows[2]^2,flows[3]^2}],heads) annotation(Evaluate=true);
    output Real volumeFlow;
    output Real referenceHead;
    output Real cachedHead;
    output Real difference;
  equation
    volumeFlow=if time<1 then flows[1]-2*(flows[3]-flows[1])*(1-time)
      elseif time<2 then flows[1]+(flows[3]-flows[1])*(time-1)
      elseif time<3 then flows[3]+10000*(time-2)
      elseif time<4 then flows[1]+1e-12*(2*(time-3)-1)
      elseif time<5 then flows[2]+1e-12*(2*(time-4)-1)
      else flows[3]+1e-12*(2*(time-5)-1);
    referenceHead=Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.quadraticFlow(volumeFlow,flows,heads);
    cachedHead=CPSFactoryCurveCache.cachedQuadraticFlow(volumeFlow,coefficients,min(flows),max(flows),min(heads),max(heads));
    difference=cachedHead-referenceHead;
    assert(abs(difference)<=1e-9+1e-12*abs(referenceHead),"Cached curve differs from MSL reference");
  end CurveProbe;

  model CurveEquivalence
    CurveProbe utility;
    CurveProbe product(flows={0,.00002,.00006},heads={15,12,0});
    annotation(experiment(StopTime=6,Tolerance=1e-10));
  end CurveEquivalence;
  annotation(uses(Modelica(version="4.1.0")));
end CPSFactoryAllCurveCache;
