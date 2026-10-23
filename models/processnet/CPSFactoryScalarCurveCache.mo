within ;
package CPSFactoryScalarCurveCache
  "Same cached curves with scalar coefficient arguments, without temporary arrays"
  function scalarQuadraticFlow
    extends Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.baseFlow;
    input Real c0;
    input Real c1;
    input Real c2;
    input Real minimumFlow;
    input Real maximumFlow;
    input Real minimumHead;
    input Real maximumHead;
  algorithm
    if V_flow < minimumFlow then
      head := maximumHead+(V_flow-minimumFlow)*(c1+2*c2*minimumFlow);
    elseif V_flow > maximumFlow then
      head := minimumHead+(V_flow-maximumFlow)*(c1+2*c2*maximumFlow);
    else
      head := c0+V_flow*(c1+V_flow*c2);
    end if;
    annotation(Inline=false,smoothOrder=1,
      Documentation(info="<html><p>Scalar-argument specialization of CPSFactoryCurveCache.cachedQuadraticFlow. Arithmetic and both linear tails are unchanged. Keeping an explicit function call preserves the intended finite-difference path; generated callbacks must still be inspected.</p></html>"));
  end scalarQuadraticFlow;

  model Factory
    extends CPSFactoryAllCurveCache.Factory(
      supply(pump(redeclare function flowCharacteristic=scalarQuadraticFlow(
        c0=supplyCurveCoefficients[1],c1=supplyCurveCoefficients[2],c2=supplyCurveCoefficients[3],
        minimumFlow=min(supplyNominalFlow),maximumFlow=max(supplyNominalFlow),
        minimumHead=min(supplyNominalHead),maximumHead=max(supplyNominalHead)))),
      hot(pump(redeclare function flowCharacteristic=scalarQuadraticFlow(
        c0=supplyCurveCoefficients[1],c1=supplyCurveCoefficients[2],c2=supplyCurveCoefficients[3],
        minimumFlow=min(supplyNominalFlow),maximumFlow=max(supplyNominalFlow),
        minimumHead=min(supplyNominalHead),maximumHead=max(supplyNominalHead)))),
      cold(pump(redeclare function flowCharacteristic=scalarQuadraticFlow(
        c0=supplyCurveCoefficients[1],c1=supplyCurveCoefficients[2],c2=supplyCurveCoefficients[3],
        minimumFlow=min(supplyNominalFlow),maximumFlow=max(supplyNominalFlow),
        minimumHead=min(supplyNominalHead),maximumHead=max(supplyNominalHead)))),
      concentration(productPump(redeclare function flowCharacteristic=scalarQuadraticFlow(
        c0=productCurveCoefficients[1],c1=productCurveCoefficients[2],c2=productCurveCoefficients[3],
        minimumFlow=min(productNominalFlow),maximumFlow=max(productNominalFlow),
        minimumHead=min(productNominalHead),maximumHead=max(productNominalHead)))));
  end Factory;

  model QuarterLitre
    extends Factory(supplyPumpVolume=.00025);
  end QuarterLitre;

  model OneLitre
    extends Factory(supplyPumpVolume=.001);
  end OneLitre;

  model CurveProbe
    extends CPSFactoryAllCurveCache.CurveProbe;
    output Real scalarHead;
    output Real scalarDifference;
  equation
    scalarHead=scalarQuadraticFlow(volumeFlow,coefficients[1],coefficients[2],coefficients[3],
      min(flows),max(flows),min(heads),max(heads));
    scalarDifference=scalarHead-cachedHead;
    assert(abs(scalarDifference)<=1e-9+1e-12*abs(cachedHead),"Scalar/vector cached curve mismatch");
  end CurveProbe;

  model CurveEquivalence
    CurveProbe utility;
    CurveProbe product(flows={0,.00002,.00006},heads={15,12,0});
    annotation(experiment(StopTime=6,Tolerance=1e-10));
  end CurveEquivalence;
  annotation(uses(Modelica(version="4.1.0")));
end CPSFactoryScalarCurveCache;
