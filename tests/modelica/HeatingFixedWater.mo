model HeatingFixedWater
  extends Modelica.Fluid.Examples.HeatingSystem(
    redeclare package Medium=Modelica.Media.Water.ConstantPropertyLiquidWater,
    system(energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial));
end HeatingFixedWater;
