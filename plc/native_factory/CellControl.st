(* Actual IEC 61131-3 cell logic, executed by OpenPLC Runtime v4.
   Req/Ack identify I/O transactions; SimTick is authoritative 100ms simulation
   time. Wall-clock PLC scans never advance a simulated dwell on their own. *)
PROGRAM CellControl
VAR
 Req AT %MW0 : UINT;
 SimTick AT %MW1 : UINT;
 EStop AT %MW2 : UINT;
 SpawnClearA AT %MW3 : UINT;
 SpawnClearB AT %MW4 : UINT;
 PickPresentA AT %MW5 : UINT;
 PickPresentB AT %MW6 : UINT;
 Holding AT %MW7 : UINT;
 MachinePresent AT %MW8 : UINT;
 RobotClear AT %MW9 : UINT;
 MachineRequest AT %MW10 : UINT;
 Reset AT %MW11 : UINT;
 CapacityA AT %MW12 : UINT;
 CapacityB AT %MW13 : UINT;
 SelectedLine AT %MW14 : UINT;
 OutfeedClear AT %MW15 : UINT;
 Ack AT %MW64 : UINT;
 FillPermitA AT %MW65 : UINT;
 FillPermitB AT %MW66 : UINT;
 BeltRunA AT %MW67 : UINT;
 BeltRunB AT %MW68 : UINT;
 GripPermit AT %MW69 : UINT;
 MachineAccepted AT %MW70 : UINT;
 MachineBusy AT %MW71 : UINT;
 MachineDone AT %MW72 : UINT;
 RejectedRequests AT %MW73 : UINT;
 SafeLatched AT %MW74 : UINT;
 ClockEcho AT %MW75 : UINT;
 OutfeedPermit AT %MW76 : UINT;
 LastTick : UINT;
 Delta : UDINT;
 Dwell : UDINT;
 LastMachineRequest : UINT;
 NewlyStarted : BOOL;
END_VAR
IF Req <> Ack THEN
 IF SimTick >= LastTick THEN
  Delta := UINT_TO_UDINT(SimTick) - UINT_TO_UDINT(LastTick);
 ELSE
  Delta := 65536 - UINT_TO_UDINT(LastTick) + UINT_TO_UDINT(SimTick);
 END_IF;
 IF Delta > 10 THEN SafeLatched := 1; END_IF;
 IF EStop <> 0 THEN SafeLatched := 1; END_IF;
 IF Reset <> 0 AND EStop = 0 THEN SafeLatched := 0; END_IF;
 LastTick := SimTick;
 MachineAccepted := 0;
 NewlyStarted := FALSE;
 IF SafeLatched = 0 THEN
  FillPermitA := 0; FillPermitB := 0;
  IF SpawnClearA <> 0 AND CapacityA <> 0 THEN FillPermitA := 1; END_IF;
  IF SpawnClearB <> 0 AND CapacityB <> 0 THEN FillPermitB := 1; END_IF;
  BeltRunA := 1; BeltRunB := 1;
  IF PickPresentA <> 0 THEN BeltRunA := 0; END_IF;
  IF PickPresentB <> 0 THEN BeltRunB := 0; END_IF;
  OutfeedPermit := OutfeedClear;
  GripPermit := 0;
  IF (SelectedLine = 1 AND PickPresentA <> 0) OR
     (SelectedLine = 2 AND PickPresentB <> 0) OR
     (MachinePresent <> 0 AND MachineDone <> 0) THEN GripPermit := 1; END_IF;
  IF MachineRequest <> 0 AND LastMachineRequest = 0 THEN
   IF MachinePresent <> 0 AND RobotClear <> 0 AND Holding = 0 AND MachineBusy = 0 THEN
    MachineBusy := 1; MachineDone := 0; Dwell := 0; MachineAccepted := 1; NewlyStarted := TRUE;
   ELSE RejectedRequests := RejectedRequests + 1;
   END_IF;
  END_IF;
  IF MachineBusy <> 0 THEN
   IF MachinePresent = 0 OR RobotClear = 0 THEN
    MachineBusy := 0; MachineDone := 0; Dwell := 0;
   ELSE
    IF NOT NewlyStarted THEN Dwell := Dwell + Delta; END_IF;
    IF Dwell >= 30 THEN MachineBusy := 0; MachineDone := 1; END_IF;
   END_IF;
  END_IF;
  IF MachinePresent = 0 AND MachineBusy = 0 THEN MachineDone := 0; END_IF;
 ELSE
  FillPermitA := 0; FillPermitB := 0; BeltRunA := 0; BeltRunB := 0;
  GripPermit := 0; MachineBusy := 0; MachineDone := 0; Dwell := 0;
  OutfeedPermit := 0;
 END_IF;
 LastMachineRequest := MachineRequest;
 ClockEcho := SimTick;
 Ack := Req;
END_IF;
END_PROGRAM

CONFIGURATION Config0
 RESOURCE Res0 ON PLC
  TASK MainTask(INTERVAL := T#20ms, PRIORITY := 1);
  PROGRAM Main WITH MainTask : CellControl;
 END_RESOURCE
END_CONFIGURATION
