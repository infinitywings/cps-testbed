within ;
package CPSFiniteFeedReferenceV2 "Contained plant with explicit signal equations, no root input override"
  model Normal
    CPSFiniteFeedV3.Dual plant;
  equation
    plant.sourceA=if time>=5 and time<450 then 1 else 0;
    plant.sourceB=if time>=5 and time<450 then 1 else 0;
    plant.commandA=if time>=2 and time<300 then 1 else 0;
    plant.commandB=if time>=2 and time<300 then 1 else 0;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=600,Tolerance=1e-10));
  end Normal;

  model Blocked
    CPSFiniteFeedV3.Dual plant;
  equation
    plant.sourceA=if time>=5 and time<450 then 1 else 0;
    plant.sourceB=if time>=5 and time<450 then 1 else 0;
    plant.commandA=0;plant.commandB=0;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=600,Tolerance=1e-10));
  end Blocked;
end CPSFiniteFeedReferenceV2;
