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
end CPSWetTransferGate;
