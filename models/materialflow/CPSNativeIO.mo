within ;
package CPSNativeIO "Native process-input fixture using the existing physical source components"
  partial model SourceHardware
    parameter Real initialMass=150,area=.2,initialFraction=0;
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    CPSWetProduction.SharedSupply source(redeclare model PumpModel=CPSWetBuildings.PTPump,
      initialMass=initialMass,area=area,initialFraction=initialFraction,
      useSuction=true,useExtensiveStates=false,raw(stock(use_Re=true)));
    CPSWetProduction.MeteredPipe feed[2](each nominalFlow=.08,each useExtensiveStates=false,
      each solveEquilibriumInitial=true);
    CPSWetProduction.Inventory receiver[2](each nPorts=1,each initialMass=.5,each crossArea=.015,
      each height=1,each useExtensiveStates=false,each stock(use_Re=true));
    output Real totalMass=source.mass+sum(feed.mass)+sum(receiver.mass);
    output Real totalTracer=source.tracerMass+sum(feed.tracerMass)+sum(receiver.tracerMass);
    output Real totalEnergy=source.energy+sum(feed.energy)+sum(receiver.energy);
    output Real totalMechanical=source.mechanicalExchange+sum(feed.mechanicalExchange)+sum(receiver.mechanicalExchange);
    output Real totalWork=source.work;
  equation
    source.filterFactor=1;
    for i in 1:2 loop
      connect(source.branches[i],feed[i].inlet);
      connect(feed[i].outlet,receiver[i].ports[1]);
    end for;
  end SourceHardware;

  model WaterInput
    "Staged inputs are latched atomically only on a commit edge"
    extends SourceHardware;
    input Real requestedPump(start=0);
    input Real requestedFeedA(start=0);
    input Real requestedFeedB(start=0);
    input Real requestedEpoch(start=0);
    input Boolean commitRequest(start=false);
    discrete Real appliedPump(start=0,fixed=true);
    discrete Real appliedFeedA(start=0,fixed=true);
    discrete Real appliedFeedB(start=0,fixed=true);
    discrete Real ackEpoch(start=0,fixed=true);
    discrete Real ackTime(start=0,fixed=true);
    discrete Real rejectedCommits(start=0,fixed=true);
    output Real consumedEpoch=ackEpoch;
    output Real consumedAt=ackTime;
  equation
    source.pumpCommand=appliedPump;
    feed[1].command=appliedFeedA;feed[2].command=appliedFeedB;
    when change(commitRequest) then
      if requestedEpoch==pre(ackEpoch)+1 and
          requestedPump>=0 and requestedPump<=1 and
          requestedFeedA>=0 and requestedFeedA<=1 and requestedFeedB>=0 and requestedFeedB<=1 then
        appliedPump=requestedPump;appliedFeedA=requestedFeedA;appliedFeedB=requestedFeedB;
        ackEpoch=requestedEpoch;ackTime=time;rejectedCommits=pre(rejectedCommits);
      elseif requestedEpoch==pre(ackEpoch) and requestedPump==pre(appliedPump) and
          requestedFeedA==pre(appliedFeedA) and requestedFeedB==pre(appliedFeedB) then
        appliedPump=pre(appliedPump);appliedFeedA=pre(appliedFeedA);appliedFeedB=pre(appliedFeedB);
        ackEpoch=pre(ackEpoch);ackTime=pre(ackTime);rejectedCommits=pre(rejectedCommits);
      else
        appliedPump=pre(appliedPump);appliedFeedA=pre(appliedFeedA);appliedFeedB=pre(appliedFeedB);
        ackEpoch=pre(ackEpoch);ackTime=pre(ackTime);rejectedCommits=pre(rejectedCommits)+1;
      end if;
    end when;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-10));
  end WaterInput;

  model WaterReference
    "The original source calibration program applied through the same latch"
    WaterInput plant;
  equation
    plant.requestedPump=if time>=1 then .8 else 0;
    plant.requestedFeedA=if time>=2 then 1 else 0;
    plant.requestedFeedB=if time>=10 then 1 else 0;
    plant.requestedEpoch=if time>=10 then 3 else if time>=2 then 2 else if time>=1 then 1 else 0;
    plant.commitRequest=(time>=1 and time<2) or time>=10;
  end WaterReference;

  model StockInput
    extends WaterInput(initialMass=100,area=.15,initialFraction=2e-6);
  end StockInput;

  model StockReference
    extends WaterReference(plant(initialMass=100,area=.15,initialFraction=2e-6));
  end StockReference;
end CPSNativeIO;
