within ;
package CPSWetTransferGate "Cold active-transfer gate reference of the adopted single default line; plant unchanged"
  model ColdTransferReference
    "Offline fixed programme: the 20 s source-line schedule, then recirculation and the three transfers"
    CPSWetSmoothCheck.FeedLineInput plant;
  equation
    // water_pump, stock_pump, water_inlet, stock_inlet, recirculate, to_reactor, to_buffer, to_receiver
    plant.requested={if time>=1 then .8 else 0,if time>=1 then .8 else 0,
      if time>=2 then 1 else 0,if time>=10 then 1 else 0,if time>=20 then 1 else 0,
      if time>=22 then 1 else 0,if time>=24 then 1 else 0,if time>=26 then 1 else 0};
    plant.requestedEpoch=if time>=26 then 7 else if time>=24 then 6 else if time>=22 then 5 else
      if time>=20 then 4 else if time>=10 then 3 else if time>=2 then 2 else if time>=1 then 1 else 0;
    // One commit toggle per epoch, matching the live owner's alternating commit bit.
    plant.commitRequest=(time>=1 and time<2) or (time>=10 and time<20) or (time>=22 and time<24) or time>=26;
  end ColdTransferReference;

  model CloseTripReference
    "Offline fixed programme: the cold-transfer schedule, then closures that drive reactor-low and buffer-low trips"
    CPSWetSmoothCheck.FeedLineInput plant;
  equation
    // Pumps off at 66 s; stock inlet closed at 34 s, water at 38 s, recirculation at 42 s, mix->reactor at 30 s.
    // reactor->buffer and buffer->receiver stay commanded open; only the local switches may cut them.
    plant.requested={if time>=1 and time<66 then .8 else 0,if time>=1 and time<66 then .8 else 0,
      if time>=2 and time<38 then 1 else 0,if time>=10 and time<34 then 1 else 0,if time>=20 and time<42 then 1 else 0,
      if time>=22 and time<30 then 1 else 0,if time>=24 then 1 else 0,if time>=26 then 1 else 0};
    plant.requestedEpoch=if time>=66 then 12 else if time>=42 then 11 else if time>=38 then 10 else if time>=34 then 9 else
      if time>=30 then 8 else if time>=26 then 7 else if time>=24 then 6 else if time>=22 then 5 else
      if time>=20 then 4 else if time>=10 then 3 else if time>=2 then 2 else if time>=1 then 1 else 0;
    plant.commitRequest=(time>=1 and time<2) or (time>=10 and time<20) or (time>=22 and time<24) or
      (time>=26 and time<30) or (time>=34 and time<38) or (time>=42 and time<66);
  end CloseTripReference;
end CPSWetTransferGate;
