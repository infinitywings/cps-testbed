within ;
package CPSFiniteFeedReference "Same physical model and frozen schedules in a native solver"
  model Normal
    extends CPSFiniteFeedV3.Dual(
      sourceA=if time>=5 and time<450 then 1 else 0,
      sourceB=if time>=5 and time<450 then 1 else 0,
      commandA=if time>=2 and time<300 then 1 else 0,
      commandB=if time>=2 and time<300 then 1 else 0);
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=600,Tolerance=1e-10));
  end Normal;

  model Blocked
    extends CPSFiniteFeedV3.Dual(
      sourceA=if time>=5 and time<450 then 1 else 0,
      sourceB=if time>=5 and time<450 then 1 else 0,
      commandA=0,commandB=0);
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=600,Tolerance=1e-10));
  end Blocked;
end CPSFiniteFeedReference;
