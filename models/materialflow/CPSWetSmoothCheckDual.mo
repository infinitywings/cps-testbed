within ;
package CPSWetSmoothCheckDual "Opt-in dual-line wrapper of the adopted smooth-check candidate; single-line packages unchanged"
  model FeedLineInput
    "CPSNativeLine.DualFeedLineInput with the CPSWetSmoothCheck checks at every site of both lines"
    extends CPSWetSmoothCheck.FeedLineInput(nLines=2);
  end FeedLineInput;

  model FeedLineReference
    "Offline fixed programme: the single-line reference schedule applied to both lines at the same times"
    FeedLineInput plant;
  equation
    plant.requested={if time>=1 then .8 else 0,if time>=1 then .8 else 0,
      if time>=2 then 1 else 0,if time>=10 then 1 else 0,0,0,0,0,
      if time>=2 then 1 else 0,if time>=10 then 1 else 0,0,0,0,0};
    plant.requestedEpoch=if time>=10 then 3 else if time>=2 then 2 else if time>=1 then 1 else 0;
    plant.commitRequest=(time>=1 and time<2) or time>=10;
  end FeedLineReference;
end CPSWetSmoothCheckDual;
