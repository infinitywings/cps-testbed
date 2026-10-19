model HeatingInitial
  extends Modelica.Fluid.Examples.HeatingSystem(
    system(energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial));
end HeatingInitial;
