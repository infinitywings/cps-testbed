within ;
package CPSFactorySupplyStorageSensitivity
  model QuarterLitre
    extends CPSFactorySupplyStorage(supplyPumpVolume=0.00025);
  end QuarterLitre;
  model OneLitre
    extends CPSFactorySupplyStorage(supplyPumpVolume=0.001);
  end OneLitre;
  annotation(uses(Modelica(version="4.1.0")));
end CPSFactorySupplyStorageSensitivity;
