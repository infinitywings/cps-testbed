model FmiProbe "Analytical first-order fixture for the actual FMI runtime"
  input Real command(start=0);
  output Real state(start=0, fixed=true);
  output Real integral(start=0, fixed=true);
equation
  der(state)=(command-state)/0.5;
  der(integral)=state;
  annotation(experiment(Tolerance=1e-10));
end FmiProbe;
