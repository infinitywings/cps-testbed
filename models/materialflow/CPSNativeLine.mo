within ;
package CPSNativeLine "Native source/line integration; thermal production remains a separate gate"
  model CommandLatch
    parameter Integer n(min=1)=8;
    input Real requested[n];
    input Real requestedEpoch;
    input Boolean commit;
    discrete Real applied[n](each start=0,each fixed=true);
    discrete Real consumedEpoch(start=0,fixed=true);
    discrete Real consumedAt(start=0,fixed=true);
    discrete Real rejectedCommits(start=0,fixed=true);
  equation
    when change(commit) then
      if requestedEpoch==pre(consumedEpoch)+1 and min(requested)>=0 and max(requested)<=1 then
        applied=requested;consumedEpoch=requestedEpoch;consumedAt=time;
        rejectedCommits=pre(rejectedCommits);
      elseif requestedEpoch==pre(consumedEpoch) and
          sum({if requested[i]==pre(applied[i]) then 0 else 1 for i in 1:n})==0 then
        applied=pre(applied);consumedEpoch=pre(consumedEpoch);consumedAt=pre(consumedAt);
        rejectedCommits=pre(rejectedCommits);
      else
        applied=pre(applied);consumedEpoch=pre(consumedEpoch);consumedAt=pre(consumedAt);
        rejectedCommits=pre(rejectedCommits)+1;
      end if;
    end when;
  end CommandLatch;

  model CommandedLine
    extends CPSWetBuildings.PTPreparationLineHardware;
    input Real command[6] "Water, stock, recirculate, mix-to-reactor, reactor-to-buffer, buffer-to-receiver";
    parameter Boolean enableProtection=true;
    parameter Boolean mixLowHysteresis=false
      "Plan H-fix: mix-low cut on the combined mix level, latch below 0.015 m, release above 0.040 m (false = pre-revision mix2-only rule)"
      annotation(Evaluate=true);
    Boolean mixLowLatched(start=false) "Plan H-fix latch; constant false when mixLowHysteresis is off";
    parameter Boolean inletHighHysteresis=false
      "Plan H-fix v3: inlet-high latches above 0.85 m in either tank and releases when both are below 0.80 m (false = pre-revision)"
      annotation(Evaluate=true);
    Boolean inletHighLatched(start=false) "Plan H-fix v3 latch; constant false when inletHighHysteresis is off";
    output Boolean inletHigh=if inletHighHysteresis then inletHighLatched else mix1.level>.85 or mix2.level>.85;
    output Boolean recirculationLow=mix1.level<.015;
    output Boolean reactorHigh=reactor.level>.85;
    output Boolean bufferHigh=buffer.level>.68;
    output Boolean receiverHigh=receiver.level>.85;
    output Boolean temperatureHigh=reactor.temperature>343.15;
    output Real effective[6];
  initial equation
    if mixLowHysteresis then
      pre(mixLowLatched)=false;
    end if;
    if inletHighHysteresis then
      pre(inletHighLatched)=false;
    end if;
  equation
    if mixLowHysteresis then
      when (mix1.level+mix2.level)/2<.015 then
        mixLowLatched=true;
      elsewhen (mix1.level+mix2.level)/2>.04 then
        mixLowLatched=false;
      end when;
    else
      mixLowLatched=false;
    end if;
    if inletHighHysteresis then
      when mix1.level>.85 or mix2.level>.85 then
        inletHighLatched=true;
      elsewhen mix1.level<.80 and mix2.level<.80 then
        inletHighLatched=false;
      end when;
    else
      inletHighLatched=false;
    end if;
    // Local independent switches read the physical apparatus, outside the
    // replaceable remote controller/attacker observation path.
    effective[1]=if enableProtection and inletHigh then 0 else command[1];
    effective[2]=if enableProtection and inletHigh then 0 else command[2];
    // Plan H-fix: with the isolating valve, inletHigh also stops recirculation (it lifted mix2 past the switch in plan H).
    effective[3]=if enableProtection and (recirculationLow or (isolatingRecirculation and inletHigh)) then 0 else command[3];
    effective[4]=if enableProtection and (reactorHigh or
      (if mixLowHysteresis then mixLowLatched else mix2.level<.015)) then 0 else command[4];
    effective[5]=if enableProtection and (bufferHigh or reactor.level<.015 or temperatureHigh) then 0 else command[5];
    effective[6]=if enableProtection and (receiverHigh or buffer.level<.015) then 0 else command[6];
    waterFeed.command=effective[1];stockFeed.command=effective[2];recirculation.command=effective[3];
    toReactor.command=effective[4];toBuffer.command=effective[5];toReceiver.command=effective[6];
    dischargeEnabled=1;
  end CommandedLine;

  model FeedLineInput
    parameter Integer nLines(min=1,max=2)=1;
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,
      m_flow_small=1e-7,massDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
      energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial);
    CPSWetProduction.SharedSupply water(redeclare model PumpModel=CPSWetBuildings.PTPump,
      initialMass=150,area=.2,useSuction=true,useExtensiveStates=false,raw(stock(use_Re=true)));
    CPSWetProduction.SharedSupply stock(redeclare model PumpModel=CPSWetBuildings.PTPump,
      initialMass=100,area=.15,initialFraction=2e-6,useSuction=true,useExtensiveStates=false,raw(stock(use_Re=true)));
    CommandedLine line[nLines];
    input Real requested[2+6*nLines](each start=0);
    input Real requestedEpoch(start=0);
    input Boolean commitRequest(start=false);
    CommandLatch latch(n=2+6*nLines);
    output Real consumedEpoch=latch.consumedEpoch,consumedAt=latch.consumedAt;
    output Real applied[2+6*nLines]=latch.applied;
    output Real rejectedCommits=latch.rejectedCommits;
    output Real totalMass=water.mass+stock.mass+sum(line.mass);
    output Real totalTracer=water.tracerMass+stock.tracerMass+sum(line.tracerMass);
    output Real totalEnergy=water.energy+stock.energy+sum(line.energy);
    output Real totalMechanical=water.mechanicalExchange+stock.mechanicalExchange+sum(line.mechanicalExchange);
    output Real totalWork=water.work+stock.work+sum(line.work);
  equation
    latch.requested=requested;latch.requestedEpoch=requestedEpoch;latch.commit=commitRequest;
    water.filterFactor=1;stock.filterFactor=1;
    water.pumpCommand=latch.applied[1];stock.pumpCommand=latch.applied[2];
    for i in 1:nLines loop
      connect(water.branches[i],line[i].waterIn);connect(stock.branches[i],line[i].stockIn);
      line[i].command=latch.applied[3+6*(i-1):8+6*(i-1)];
    end for;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=20,Tolerance=1e-10));
  end FeedLineInput;

  model DualFeedLineInput
    extends FeedLineInput(nLines=2);
  end DualFeedLineInput;

  model FeedLineReference
    replaceable model PlantModel=FeedLineInput;
    PlantModel plant;
  equation
    plant.requested={if time>=1 then .8 else 0,if time>=1 then .8 else 0,
      if time>=2 then 1 else 0,if time>=10 then 1 else 0,0,0,0,0};
    plant.requestedEpoch=if time>=10 then 3 else if time>=2 then 2 else if time>=1 then 1 else 0;
    plant.commitRequest=(time>=1 and time<2) or time>=10;
  end FeedLineReference;

  model PreopenFeedLineInput
    "Candidate normally-open recycle valve initialization; all hardware states retained"
    extends FeedLineInput(water(bypass(drive(initialPosition=1))),stock(bypass(drive(initialPosition=1))));
  end PreopenFeedLineInput;

  model PreopenFeedLineReference
    extends FeedLineReference(redeclare model PlantModel=PreopenFeedLineInput);
  end PreopenFeedLineReference;

  model PreopenSourceReference
    "One-factor comparison to the original admitted water-source program"
    extends CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated(source(bypass(drive(initialPosition=1))));
  end PreopenSourceReference;
end CPSNativeLine;
