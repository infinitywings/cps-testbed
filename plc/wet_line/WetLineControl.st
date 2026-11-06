(* IEC 61131-3 port of the wet-line recipe controller (sim/materialflow/recipe_plc.py), the per-line dosing
   sequencer (sim/materialflow/fill_sequencer.py) and the runner's per-batch filling hold
   (setup/run_native_recipe.py), executed by the pinned official OpenPLC Runtime v4.

   Scope: the steady-local filling plants (thermal line with CIP drain and receiver dosing heads), one or two lines.
   Req/Ack identify I/O transactions; SimTick (0.1 s) is the only time base. A wall-clock scan without a new Req
   changes nothing. Measurements arrive as signed 64-bit fixed point with 2^-40 resolution; commands leave as
   per-mille words (0, 800, 1000). Local plant protections are not part of this program. Floating-point
   expressions keep the Python evaluation order so that both implementations can be compared tick by tick. *)

FUNCTION_BLOCK LineRecipe
  VAR_INPUT
    Line : INT;
    Steps : ARRAY[1..4] OF INT;  (* 1 = R1, 2 = R2, 3 = CIP, 0 = end of programme *)
    StartS : LREAL;
  END_VAR
  VAR_OUTPUT
    Phase : INT := 0;  (* 0 wait 1 water 2 stock 3 mix 4 transfer 5 heat 6 hold 7 cool 8 release 9 done
                          10 cip_fill 11 cip_transfer 12 cip_heat 13 cip_circulate 14 cip_drain *)
    StepNo : INT := 0;  (* zero-based programme index, as in the Python log *)
    Released : INT := 0;
    Accepted : WORD := 0;  (* bit k: programme step k accepted *)
    Rinse : INT := 0;
    WaterInlet, StockInlet, Recirculate, ToReactor, HotJacket, ColdJacket, ToBuffer, ToWaste, ToReceiver : LREAL := 0.0;
    DOpen : BOOL := FALSE;
    DStalls : INT := 0;
    NTrans : INT := 0;  (* transitions entered during this transaction *)
    TransTo : ARRAY[1..4] OF INT;
    TransStep : ARRAY[1..4] OF INT;
    Overflow : BOOL := FALSE;
    Charges : INT := 0;
    PlannedShare, HeelD, BatchB : LREAL := 0.0;
    Since, HoldS, HeelShare, DownstreamShare, StockTarget : LREAL := 0.0;
  END_VAR
  VAR
    RinseStartKg, MarkT, MarkV, DMarkT, DMarkB, DStalledAt : LREAL := 0.0;
    DStalledSet : BOOL := FALSE;
    Tn, Mix, Reactor, Buffer, F1, F2, Receiver, TR : LREAL;
    Hold : BOOL;
    BatchKg, Share, SetpointK, HoldTargetS, ReleaseK : LREAL;
    Recipe, Again, Done, Ph : INT;
    Hot, Cold, WaterTarget : LREAL;
  END_VAR

  METHOD PUBLIC Enter : BOOL
    VAR_INPUT
      ToPhase : INT;
    END_VAR
    IF NTrans < 4 THEN
      NTrans := NTrans + 1;
      TransTo[NTrans] := ToPhase;
      TransStep[NTrans] := StepNo;
    ELSE
      Overflow := TRUE;
    END_IF;
    Phase := ToPhase;
    Since := Tn;
    Enter := TRUE;
  END_METHOD

  METHOD PUBLIC CurrentRecipe : INT
    IF StepNo < 4 THEN
      CurrentRecipe := Steps[StepNo + 1];
    ELSE
      CurrentRecipe := 0;
    END_IF;
  END_METHOD

  METHOD PUBLIC LoadRecipe : BOOL
    IF Recipe = 1 THEN
      BatchKg := 20.0; Share := 0.3; SetpointK := 328.15; HoldTargetS := 180.0; ReleaseK := 309.15;
    ELSE
      BatchKg := 18.0; Share := 0.6; SetpointK := 333.15; HoldTargetS := 240.0; ReleaseK := 309.15;
    END_IF;
    LoadRecipe := TRUE;
  END_METHOD

  METHOD PUBLIC SetLine : BOOL
    VAR_INPUT
      OnWater, OnStock, OnRecirculate, OnReactor, OnHot, OnCold, OnBuffer, OnWaste : LREAL;
    END_VAR
    WaterInlet := OnWater; StockInlet := OnStock; Recirculate := OnRecirculate; ToReactor := OnReactor;
    HotJacket := OnHot; ColdJacket := OnCold; ToBuffer := OnBuffer; ToWaste := OnWaste;
    SetLine := TRUE;
  END_METHOD

  METHOD PUBLIC NextStep : BOOL
    StepNo := StepNo + 1; HoldS := 0.0; Rinse := 0;
    IF CurrentRecipe() <> 0 THEN
      Enter(ToPhase := 0);
    ELSE
      Enter(ToPhase := 9);
    END_IF;
    NextStep := TRUE;
  END_METHOD

  METHOD PUBLIC CheckTransfer : BOOL
    VAR_INPUT
      AfterPhase : INT;
    END_VAR
    IF Tn - MarkT >= 60.0 THEN
      IF MarkV - Mix < 0.05 AND Tn - Since >= 60.0 THEN
        Enter(ToPhase := AfterPhase);
      END_IF;
      MarkT := Tn; MarkV := Mix;
    END_IF;
    IF (Phase = 4 OR Phase = 11) AND Mix < 1.8 THEN
      Enter(ToPhase := AfterPhase);
    END_IF;
    CheckTransfer := TRUE;
  END_METHOD

  METHOD PUBLIC StepCip : BOOL
    VAR
      OnW, OnR : LREAL;
    END_VAR
    Done := 0;
    IF Phase = 0 THEN
      Rinse := 1; RinseStartKg := Mix; Enter(ToPhase := 10);
    END_IF;
    IF Phase = 10 AND Mix >= RinseStartKg + 4.0 THEN
      Enter(ToPhase := 11); MarkT := Tn; MarkV := Mix;
    END_IF;
    IF Phase = 11 THEN
      IF Rinse = 1 THEN CheckTransfer(AfterPhase := 12); ELSE CheckTransfer(AfterPhase := 14); END_IF;
    END_IF;
    IF Phase = 12 AND TR >= 318.15 THEN
      Enter(ToPhase := 13);
    END_IF;
    IF Phase = 13 AND Tn - Since >= 60.0 THEN
      Enter(ToPhase := 14);
    END_IF;
    IF Phase = 14 AND Reactor <= 0.6 THEN
      IF Rinse < 3 THEN
        Rinse := Rinse + 1; RinseStartKg := Mix; Enter(ToPhase := 10);
      ELSE
        HeelShare := 0.0;
        Accepted := Accepted OR SHL(WORD#1, StepNo);
        NextStep();
        SetLine(OnWater := 0.0, OnStock := 0.0, OnRecirculate := 0.0, OnReactor := 0.0, OnHot := 0.0, OnCold := 0.0, OnBuffer := 0.0, OnWaste := 0.0);
        Done := 1;
      END_IF;
    END_IF;
    IF Done = 0 THEN
      OnW := 0.0; OnR := 0.0;
      IF Phase = 10 THEN
        OnW := 1.0;
        IF Mix > 4.0 THEN OnR := 1.0; END_IF;
      END_IF;
      SetLine(OnWater := OnW, OnStock := 0.0, OnRecirculate := OnR, OnReactor := SEL(Phase = 11, 0.0, 1.0),
              OnHot := SEL(Phase = 12, 0.0, 1.0), OnCold := 0.0, OnBuffer := 0.0, OnWaste := SEL(Phase = 14, 0.0, 1.0));
    END_IF;
    StepCip := TRUE;
  END_METHOD

  METHOD PUBLIC StepLine : BOOL
    VAR
      OnW, OnS, OnRc, OnRe, OnH, OnC, OnB : LREAL;
      PlanShare : LREAL;
    END_VAR
    Again := 1;
    WHILE Again = 1 DO
      Again := 0;
      Recipe := CurrentRecipe();
      IF Recipe = 0 THEN
        SetLine(OnWater := 0.0, OnStock := 0.0, OnRecirculate := 0.0, OnReactor := 0.0, OnHot := 0.0, OnCold := 0.0, OnBuffer := 0.0, OnWaste := 0.0);
      ELSIF Recipe = 3 THEN
        StepCip();
      ELSE
        LoadRecipe();
        Done := 0;
        IF Phase = 0 AND Tn >= StartS AND NOT Hold THEN
          (* Heel-aware charging with the downstream-heel plan of the filling plants. *)
          HeelD := Buffer + Receiver;
          BatchB := BatchKg + Reactor - 1.8 - 1.0;
          PlanShare := Share + (Share - DownstreamShare) * HeelD / BatchB;
          PlannedShare := PlanShare;
          Charges := Charges + 1;
          StockTarget := MIN(MAX(PlanShare * (BatchKg + Reactor) - HeelShare * (Mix + Reactor), 0.0), BatchKg - Mix);
          Enter(ToPhase := 1);
        END_IF;
        WaterTarget := BatchKg - StockTarget;
        IF Phase = 1 AND Mix >= WaterTarget THEN Enter(ToPhase := 2); END_IF;
        IF Phase = 2 AND Mix >= BatchKg THEN Enter(ToPhase := 3); END_IF;
        IF Phase = 3 AND Tn - Since >= 120.0 AND ABS(F1 - F2) < 3.0E-8 THEN
          Enter(ToPhase := 4); MarkT := Tn; MarkV := Mix;
        END_IF;
        IF Phase = 4 THEN CheckTransfer(AfterPhase := 5); END_IF;
        IF Phase = 5 AND TR >= SetpointK - 1.5 THEN Enter(ToPhase := 6); END_IF;
        IF Phase = 6 THEN
          IF ABS(TR - SetpointK) <= 1.0 THEN HoldS := HoldS + 0.1; END_IF;
          IF HoldS >= HoldTargetS THEN
            Enter(ToPhase := 7);
            Accepted := Accepted OR SHL(WORD#1, StepNo);
          END_IF;
        END_IF;
        IF Phase = 7 AND TR <= ReleaseK THEN Enter(ToPhase := 8); END_IF;
        IF Phase = 8 AND Reactor <= 1.0 THEN
          HeelShare := Share; DownstreamShare := Share; Released := Released + 1;
          NextStep();
          Again := 1;
          Done := 1;
        END_IF;
        IF Done = 0 THEN
          Ph := Phase;
          OnW := 0.0; OnS := 0.0; OnRc := 0.0; OnRe := 0.0; OnH := 0.0; OnC := 0.0; OnB := 0.0;
          IF Ph = 1 THEN OnW := 1.0; END_IF;
          IF Ph = 2 THEN OnS := 1.0; END_IF;
          IF (Ph = 1 OR Ph = 2 OR Ph = 3) AND Mix > 4.0 THEN OnRc := 1.0; END_IF;
          IF Ph = 4 THEN OnRe := 1.0; END_IF;
          IF Ph = 5 THEN
            OnH := 1.0;
          ELSIF Ph = 6 THEN
            (* Split range with a dead band: heat below sp - 0.5 K, cool above sp + 0.5 K, both closed in between. *)
            Hot := HotJacket; Cold := ColdJacket;
            IF TR < SetpointK - 0.5 THEN
              Hot := 1.0; Cold := 0.0;
            ELSIF TR > SetpointK + 0.5 THEN
              Hot := 0.0; Cold := 1.0;
            ELSIF ABS(TR - SetpointK) <= 0.5 * 0.5 THEN
              Hot := 0.0; Cold := 0.0;
            END_IF;
            OnH := Hot; OnC := Cold;
          ELSIF Ph = 7 THEN
            OnC := 1.0;
          END_IF;
          IF Ph = 8 AND Buffer < 10.0 THEN OnB := 1.0; END_IF;
          SetLine(OnWater := OnW, OnStock := OnS, OnRecirculate := OnRc, OnReactor := OnRe, OnHot := OnH, OnCold := OnC,
                  OnBuffer := OnB, OnWaste := 0.0);
        END_IF;
      END_IF;
    END_WHILE;
    StepLine := TRUE;
  END_METHOD

  METHOD PUBLIC StepDischarge : BOOL
    (* Buffer -> receiver whenever product is buffered; close a gravity-equalised (stalled) discharge. *)
    IF NOT DOpen AND Buffer >= 2.0 AND (NOT DStalledSet OR Buffer >= DStalledAt + 1.0) THEN
      DOpen := TRUE; DMarkT := Tn; DMarkB := Buffer; DStalledSet := FALSE;
    ELSIF DOpen THEN
      IF Buffer < 0.5 THEN
        DOpen := FALSE;
      ELSIF Tn - DMarkT >= 60.0 THEN
        IF ToBuffer <> 0.0 THEN
          DMarkT := Tn; DMarkB := Buffer;
        ELSIF DMarkB - Buffer < 0.02 THEN
          DOpen := FALSE; DStalledAt := Buffer; DStalledSet := TRUE; DStalls := DStalls + 1;
        ELSE
          DMarkT := Tn; DMarkB := Buffer;
        END_IF;
      END_IF;
    END_IF;
    IF DOpen THEN ToReceiver := 1.0; ELSE ToReceiver := 0.0; END_IF;
    StepDischarge := TRUE;
  END_METHOD

  METHOD PUBLIC Scan : BOOL
    VAR_INPUT
      Now, MixKg, ReactorKg, BufferKg, Fraction1, Fraction2, ReceiverKg, ReactorK : LREAL;
      DownstreamHold : BOOL;
    END_VAR
    Tn := Now; Mix := MixKg; Reactor := ReactorKg; Buffer := BufferKg; F1 := Fraction1; F2 := Fraction2;
    Receiver := ReceiverKg; TR := ReactorK; Hold := DownstreamHold;
    StepLine();
    StepDischarge();
    Scan := TRUE;
  END_METHOD
END_FUNCTION_BLOCK


FUNCTION_BLOCK FillLane
  VAR_OUTPUT
    State : INT := 0;  (* 0 index 1 wait 2 fill 3 tail *)
    Primed : BOOL := TRUE;
    Fill : LREAL := 0.0;
    Dones : INT := 0;  (* completed packages and purges, cumulative *)
    Opens : INT := 0;
    LastKind : INT := 0;  (* 1 package, 2 purge *)
    LastRejected : BOOL := FALSE;
    LastOpenTick : LINT := 0;
    LastReportedKg : LREAL := 0.0;
    Since, StartKg, Filtered, LastKg, LastMove : LREAL := 0.0;
    Stalled : BOOL := FALSE;
  END_VAR
  VAR
    OpenTick : LINT := 0;
  END_VAR

  METHOD PUBLIC Arm : BOOL
    VAR_INPUT
      Purge : BOOL;
    END_VAR
    Primed := NOT Purge;
    Arm := TRUE;
  END_METHOD

  (* Index and wait; returns TRUE when the lane is waiting and may open. *)
  METHOD PUBLIC Index : BOOL
    VAR_INPUT
      Now : LREAL;
    END_VAR
    IF State = 0 AND Now - Since >= 3.0 THEN State := 1; Since := Now; END_IF;
    Index := State = 1;
  END_METHOD

  METHOD PUBLIC Open : BOOL
    VAR_INPUT
      Now, Total : LREAL;
      Tick : LINT;
    END_VAR
    State := 2; Since := Now; StartKg := Total; Filtered := 0.0; LastKg := Total; LastMove := Now;
    OpenTick := Tick; Opens := Opens + 1;
    Open := TRUE;
  END_METHOD

  METHOD PUBLIC Run : BOOL
    VAR_INPUT
      Now, Total : LREAL;
    END_VAR
    VAR
      CloseAt : LREAL;
    END_VAR
    IF State = 2 THEN
      Filtered := Filtered + ((Total - StartKg) - Filtered) * 0.3934693402873666;
      IF Total > LastKg + 1.0E-6 THEN LastKg := Total; LastMove := Now; END_IF;
      IF Primed THEN CloseAt := 0.99; ELSE CloseAt := 0.25; END_IF;
      IF Filtered >= CloseAt THEN
        State := 3; Since := Now;
      ELSIF Now - LastMove >= 5.0 THEN
        State := 3; Since := Now; Stalled := TRUE;
      END_IF;
    END_IF;
    IF State = 3 THEN
      IF Total > LastKg + 1.0E-6 THEN LastKg := Total; LastMove := Now; END_IF;
      IF Now - LastMove >= 0.5 THEN
        LastRejected := Stalled; Stalled := FALSE;
        LastOpenTick := OpenTick; LastReportedKg := Total - StartKg;
        IF Primed THEN
          LastKind := 1;
        ELSE
          LastKind := 2; Primed := NOT LastRejected;
        END_IF;
        Dones := Dones + 1;
        State := 0; Since := Now;
      END_IF;
    END_IF;
    IF State = 2 THEN Fill := 1.0; ELSE Fill := 0.0; END_IF;
    Run := TRUE;
  END_METHOD
END_FUNCTION_BLOCK


PROGRAM WetLineControl
VAR
  Req AT %IW0 : UINT;
  CfgLines AT %IW1 : UINT;
  CfgPurge AT %IW2 : UINT;
  CfgSteps1 AT %IW3 : UINT;  (* four 4-bit step codes, first step in the lowest nibble *)
  CfgSteps2 AT %IW4 : UINT;
  SimTick AT %IL0 : LINT;
  CfgStart1 AT %IL1 : LINT;
  CfgStart2 AT %IL2 : LINT;
  (* Public instruments, 2^-40 fixed point: per line mix, reactor, buffer, fraction 1, fraction 2, receiver,
     head A and head B totaliser; then the reactor temperatures and the hot and cold skid temperatures. *)
  M1Mix AT %IL3 : LINT; M1Reactor AT %IL4 : LINT; M1Buffer AT %IL5 : LINT; M1F1 AT %IL6 : LINT;
  M1F2 AT %IL7 : LINT; M1Receiver AT %IL8 : LINT; M1HeadA AT %IL9 : LINT; M1HeadB AT %IL10 : LINT;
  M2Mix AT %IL11 : LINT; M2Reactor AT %IL12 : LINT; M2Buffer AT %IL13 : LINT; M2F1 AT %IL14 : LINT;
  M2F2 AT %IL15 : LINT; M2Receiver AT %IL16 : LINT; M2HeadA AT %IL17 : LINT; M2HeadB AT %IL18 : LINT;
  MT1 AT %IL19 : LINT; MT2 AT %IL20 : LINT; MHot AT %IL21 : LINT; MCold AT %IL22 : LINT;

  Ack AT %QW0 : UINT;
  SafeLatched AT %QW1 : UINT;
  Configured AT %QW2 : UINT;
  FaultCode AT %QW3 : UINT;
  AllDone AT %QW4 : UINT;
  LinesEcho AT %QW5 : UINT;
  PurgeEcho AT %QW6 : UINT;
  StepsEcho1 AT %QW7 : UINT;
  QWaterPump AT %QW8 : UINT; QStockPump AT %QW9 : UINT; QHotPump AT %QW10 : UINT; QColdPump AT %QW11 : UINT;
  QHotSource AT %QW12 : UINT; QColdSource AT %QW13 : UINT;
  StepsEcho2 AT %QW14 : UINT;
  (* Line valves, line 1 at QW16..26 and line 2 at QW32..42: water inlet, stock inlet, recirculate, to reactor,
     hot jacket, cold jacket, to buffer, to waste, to receiver, head A, head B. *)
  Q1 AT %QW16 : UINT; Q2 AT %QW17 : UINT; Q3 AT %QW18 : UINT; Q4 AT %QW19 : UINT; Q5 AT %QW20 : UINT; Q6 AT %QW21 : UINT;
  Q7 AT %QW22 : UINT; Q8 AT %QW23 : UINT; Q9 AT %QW24 : UINT; Q10 AT %QW25 : UINT; Q11 AT %QW26 : UINT;
  R1 AT %QW32 : UINT; R2 AT %QW33 : UINT; R3 AT %QW34 : UINT; R4 AT %QW35 : UINT; R5 AT %QW36 : UINT; R6 AT %QW37 : UINT;
  R7 AT %QW38 : UINT; R8 AT %QW39 : UINT; R9 AT %QW40 : UINT; R10 AT %QW41 : UINT; R11 AT %QW42 : UINT;
  (* Line status, line 1 at QW48..71 and line 2 at QW72..95. *)
  S1Phase AT %QW48 : UINT; S1Step AT %QW49 : UINT; S1Released AT %QW50 : UINT; S1Accepted AT %QW51 : UINT;
  S1Rinse AT %QW52 : UINT; S1DOpen AT %QW53 : UINT; S1DStalls AT %QW54 : UINT; S1Hold AT %QW55 : UINT;
  S1NTrans AT %QW56 : UINT; S1To1 AT %QW57 : UINT; S1St1 AT %QW58 : UINT; S1To2 AT %QW59 : UINT; S1St2 AT %QW60 : UINT;
  S1To3 AT %QW61 : UINT; S1St3 AT %QW62 : UINT; S1To4 AT %QW63 : UINT; S1St4 AT %QW64 : UINT; S1Charges AT %QW65 : UINT;
  S1AState AT %QW66 : UINT; S1BState AT %QW67 : UINT; S1ADones AT %QW68 : UINT; S1BDones AT %QW69 : UINT;
  S1APrimed AT %QW70 : UINT; S1BPrimed AT %QW71 : UINT;
  S2Phase AT %QW72 : UINT; S2Step AT %QW73 : UINT; S2Released AT %QW74 : UINT; S2Accepted AT %QW75 : UINT;
  S2Rinse AT %QW76 : UINT; S2DOpen AT %QW77 : UINT; S2DStalls AT %QW78 : UINT; S2Hold AT %QW79 : UINT;
  S2NTrans AT %QW80 : UINT; S2To1 AT %QW81 : UINT; S2St1 AT %QW82 : UINT; S2To2 AT %QW83 : UINT; S2St2 AT %QW84 : UINT;
  S2To3 AT %QW85 : UINT; S2St3 AT %QW86 : UINT; S2To4 AT %QW87 : UINT; S2St4 AT %QW88 : UINT; S2Charges AT %QW89 : UINT;
  S2AState AT %QW90 : UINT; S2BState AT %QW91 : UINT; S2ADones AT %QW92 : UINT; S2BDones AT %QW93 : UINT;
  S2APrimed AT %QW94 : UINT; S2BPrimed AT %QW95 : UINT;
  (* Last completed record per head (1A, 1B, 2A, 2B): kind, rejected, opens. *)
  K1A AT %QW96 : UINT; J1A AT %QW97 : UINT; O1A AT %QW98 : UINT;
  K1B AT %QW100 : UINT; J1B AT %QW101 : UINT; O1B AT %QW102 : UINT;
  K2A AT %QW104 : UINT; J2A AT %QW105 : UINT; O2A AT %QW106 : UINT;
  K2B AT %QW108 : UINT; J2B AT %QW109 : UINT; O2B AT %QW110 : UINT;
  ClockEcho AT %QL0 : LINT;
  P1Share AT %QL1 : LINT; P1D AT %QL2 : LINT; P1B AT %QL3 : LINT; P1Target AT %QL4 : LINT; P1HoldS AT %QL5 : LINT;
  P2Share AT %QL6 : LINT; P2D AT %QL7 : LINT; P2B AT %QL8 : LINT; P2Target AT %QL9 : LINT; P2HoldS AT %QL10 : LINT;
  T1A AT %QL11 : LINT; W1A AT %QL12 : LINT; T1B AT %QL13 : LINT; W1B AT %QL14 : LINT;
  T2A AT %QL15 : LINT; W2A AT %QL16 : LINT; T2B AT %QL17 : LINT; W2B AT %QL18 : LINT;

  L1, L2 : LineRecipe;
  A1, B1, A2, B2 : FillLane;
  LastTick : LINT := 0;
  NLines : INT := 0;
  Now : LREAL;
  WaterPump, StockPump, HotPump, ColdPump, HotSource, ColdSource : LREAL := 0.0;
  Hold1, Hold2, Open1, Open2, Drained1, Drained2, DoneNow : BOOL;
  X : ARRAY[1..20] OF LREAL;
  Th, Tc : LREAL;
  K : INT;
END_VAR

IF Req <> Ack THEN
  IF Configured = 0 THEN
    (* The recipe download is latched with the first transaction; later configuration words are only echoed. *)
    NLines := UINT_TO_INT(CfgLines);
    FOR K := 1 TO 4 DO
      L1.Steps[K] := WORD_TO_INT(SHR(UINT_TO_WORD(CfgSteps1), 4 * (K - 1)) AND WORD#16#F);
      L2.Steps[K] := WORD_TO_INT(SHR(UINT_TO_WORD(CfgSteps2), 4 * (K - 1)) AND WORD#16#F);
    END_FOR;
    L1.Line := 1; L2.Line := 2;
    L1.StartS := LINT_TO_LREAL(CfgStart1) * 9.094947017729282E-13;
    L2.StartS := LINT_TO_LREAL(CfgStart2) * 9.094947017729282E-13;
    A1.Arm(Purge := CfgPurge <> 0); B1.Arm(Purge := CfgPurge <> 0);
    A2.Arm(Purge := CfgPurge <> 0); B2.Arm(Purge := CfgPurge <> 0);
    IF NLines < 1 OR NLines > 2 THEN SafeLatched := 1; FaultCode := 3; END_IF;
    LinesEcho := CfgLines; PurgeEcho := CfgPurge; StepsEcho1 := CfgSteps1; StepsEcho2 := CfgSteps2;
    Configured := 1;
  ELSIF SimTick <> LastTick + 1 THEN
    (* A missing or repeated simulated tick latches the safe state; it is never re-synchronised silently. *)
    SafeLatched := 1; FaultCode := 1;
  END_IF;
  LastTick := SimTick;
  L1.NTrans := 0; L2.NTrans := 0;

  IF SafeLatched = 0 THEN
    Now := LINT_TO_LREAL(SimTick) * 0.1;
    X[1] := LINT_TO_LREAL(M1Mix) * 9.094947017729282E-13;
    X[2] := LINT_TO_LREAL(M1Reactor) * 9.094947017729282E-13;
    X[3] := LINT_TO_LREAL(M1Buffer) * 9.094947017729282E-13;
    X[4] := LINT_TO_LREAL(M1F1) * 9.094947017729282E-13;
    X[5] := LINT_TO_LREAL(M1F2) * 9.094947017729282E-13;
    X[6] := LINT_TO_LREAL(M1Receiver) * 9.094947017729282E-13;
    X[7] := LINT_TO_LREAL(M1HeadA) * 9.094947017729282E-13;
    X[8] := LINT_TO_LREAL(M1HeadB) * 9.094947017729282E-13;
    X[9] := LINT_TO_LREAL(M2Mix) * 9.094947017729282E-13;
    X[10] := LINT_TO_LREAL(M2Reactor) * 9.094947017729282E-13;
    X[11] := LINT_TO_LREAL(M2Buffer) * 9.094947017729282E-13;
    X[12] := LINT_TO_LREAL(M2F1) * 9.094947017729282E-13;
    X[13] := LINT_TO_LREAL(M2F2) * 9.094947017729282E-13;
    X[14] := LINT_TO_LREAL(M2Receiver) * 9.094947017729282E-13;
    X[15] := LINT_TO_LREAL(M2HeadA) * 9.094947017729282E-13;
    X[16] := LINT_TO_LREAL(M2HeadB) * 9.094947017729282E-13;
    X[17] := LINT_TO_LREAL(MT1) * 9.094947017729282E-13;
    X[18] := LINT_TO_LREAL(MT2) * 9.094947017729282E-13;
    X[19] := LINT_TO_LREAL(MHot) * 9.094947017729282E-13;
    X[20] := LINT_TO_LREAL(MCold) * 9.094947017729282E-13;

    (* Per-batch filling: a line's next batch waits until its released batch is filled down to the receiver heel. *)
    Drained1 := A1.State <= 1 AND B1.State <= 1 AND NOT L1.DOpen AND X[6] < 0.74775 + 1.0 + 0.25;
    Drained2 := A2.State <= 1 AND B2.State <= 1 AND NOT L2.DOpen AND X[14] < 0.74775 + 1.0 + 0.25;
    Hold1 := L1.Released > 0 AND NOT Drained1;
    Hold2 := L2.Released > 0 AND NOT Drained2;

    (* Shared supplies and utility skids. *)
    WaterPump := 0.8; StockPump := 0.8; HotPump := 0.8; ColdPump := 0.8;
    Th := X[19]; Tc := X[20];
    IF Th < 347.15 THEN HotSource := 1.0; ELSIF Th > 349.15 THEN HotSource := 0.0; END_IF;
    IF Tc > 294.15 THEN ColdSource := 1.0; ELSIF Tc < 292.15 THEN ColdSource := 0.0; END_IF;

    L1.Scan(Now := Now, MixKg := X[1], ReactorKg := X[2], BufferKg := X[3], Fraction1 := X[4], Fraction2 := X[5],
            ReceiverKg := X[6], ReactorK := X[17], DownstreamHold := Hold1);
    IF NLines = 2 THEN
      L2.Scan(Now := Now, MixKg := X[9], ReactorKg := X[10], BufferKg := X[11], Fraction1 := X[12], Fraction2 := X[13],
              ReceiverKg := X[14], ReactorK := X[18], DownstreamHold := Hold2);
    END_IF;

    (* Dosing heads: a batch goes to filling only once all of it is in the receiver. Lane A is scanned before B. *)
    Open1 := L1.Released > 0 AND L1.Phase <> 8 AND NOT L1.DOpen;
    IF A1.Index(Now := Now) AND Open1 THEN
      IF X[6] >= 0.74775 + 1.0 * INT_TO_LREAL(SEL(B1.State = 2, 0, 1) + 1) + 0.25 THEN A1.Open(Now := Now, Total := X[7], Tick := SimTick); END_IF;
    END_IF;
    A1.Run(Now := Now, Total := X[7]);
    IF B1.Index(Now := Now) AND Open1 THEN
      IF X[6] >= 0.74775 + 1.0 * INT_TO_LREAL(SEL(A1.State = 2, 0, 1) + 1) + 0.25 THEN B1.Open(Now := Now, Total := X[8], Tick := SimTick); END_IF;
    END_IF;
    B1.Run(Now := Now, Total := X[8]);
    IF NLines = 2 THEN
      Open2 := L2.Released > 0 AND L2.Phase <> 8 AND NOT L2.DOpen;
      IF A2.Index(Now := Now) AND Open2 THEN
        IF X[14] >= 0.74775 + 1.0 * INT_TO_LREAL(SEL(B2.State = 2, 0, 1) + 1) + 0.25 THEN A2.Open(Now := Now, Total := X[15], Tick := SimTick); END_IF;
      END_IF;
      A2.Run(Now := Now, Total := X[15]);
      IF B2.Index(Now := Now) AND Open2 THEN
        IF X[14] >= 0.74775 + 1.0 * INT_TO_LREAL(SEL(A2.State = 2, 0, 1) + 1) + 0.25 THEN B2.Open(Now := Now, Total := X[16], Tick := SimTick); END_IF;
      END_IF;
      B2.Run(Now := Now, Total := X[16]);
    END_IF;

    Drained1 := A1.State <= 1 AND B1.State <= 1 AND NOT L1.DOpen AND X[6] < 0.74775 + 1.0 + 0.25;
    Drained2 := A2.State <= 1 AND B2.State <= 1 AND NOT L2.DOpen AND X[14] < 0.74775 + 1.0 + 0.25;
    DoneNow := L1.Phase = 9 AND Drained1;
    IF NLines = 2 THEN DoneNow := DoneNow AND L2.Phase = 9 AND Drained2; END_IF;
    IF L1.Overflow OR L2.Overflow THEN FaultCode := 2; END_IF;
  ELSE
    WaterPump := 0.0; StockPump := 0.0; HotPump := 0.0; ColdPump := 0.0; HotSource := 0.0; ColdSource := 0.0;
    L1.SetLine(OnWater := 0.0, OnStock := 0.0, OnRecirculate := 0.0, OnReactor := 0.0, OnHot := 0.0, OnCold := 0.0, OnBuffer := 0.0, OnWaste := 0.0);
    L2.SetLine(OnWater := 0.0, OnStock := 0.0, OnRecirculate := 0.0, OnReactor := 0.0, OnHot := 0.0, OnCold := 0.0, OnBuffer := 0.0, OnWaste := 0.0);
    L1.ToReceiver := 0.0; L2.ToReceiver := 0.0;
    A1.Fill := 0.0; B1.Fill := 0.0; A2.Fill := 0.0; B2.Fill := 0.0;
    DoneNow := FALSE;
  END_IF;

  (* Output image. *)
  QWaterPump := LREAL_TO_UINT(WaterPump * 1000.0); QStockPump := LREAL_TO_UINT(StockPump * 1000.0);
  QHotPump := LREAL_TO_UINT(HotPump * 1000.0); QColdPump := LREAL_TO_UINT(ColdPump * 1000.0);
  QHotSource := LREAL_TO_UINT(HotSource * 1000.0); QColdSource := LREAL_TO_UINT(ColdSource * 1000.0);
  Q1 := LREAL_TO_UINT(L1.WaterInlet * 1000.0); Q2 := LREAL_TO_UINT(L1.StockInlet * 1000.0);
  Q3 := LREAL_TO_UINT(L1.Recirculate * 1000.0); Q4 := LREAL_TO_UINT(L1.ToReactor * 1000.0);
  Q5 := LREAL_TO_UINT(L1.HotJacket * 1000.0); Q6 := LREAL_TO_UINT(L1.ColdJacket * 1000.0);
  Q7 := LREAL_TO_UINT(L1.ToBuffer * 1000.0); Q8 := LREAL_TO_UINT(L1.ToWaste * 1000.0);
  Q9 := LREAL_TO_UINT(L1.ToReceiver * 1000.0); Q10 := LREAL_TO_UINT(A1.Fill * 1000.0); Q11 := LREAL_TO_UINT(B1.Fill * 1000.0);
  R1 := LREAL_TO_UINT(L2.WaterInlet * 1000.0); R2 := LREAL_TO_UINT(L2.StockInlet * 1000.0);
  R3 := LREAL_TO_UINT(L2.Recirculate * 1000.0); R4 := LREAL_TO_UINT(L2.ToReactor * 1000.0);
  R5 := LREAL_TO_UINT(L2.HotJacket * 1000.0); R6 := LREAL_TO_UINT(L2.ColdJacket * 1000.0);
  R7 := LREAL_TO_UINT(L2.ToBuffer * 1000.0); R8 := LREAL_TO_UINT(L2.ToWaste * 1000.0);
  R9 := LREAL_TO_UINT(L2.ToReceiver * 1000.0); R10 := LREAL_TO_UINT(A2.Fill * 1000.0); R11 := LREAL_TO_UINT(B2.Fill * 1000.0);

  S1Phase := INT_TO_UINT(L1.Phase); S1Step := INT_TO_UINT(L1.StepNo); S1Released := INT_TO_UINT(L1.Released);
  S1Accepted := WORD_TO_UINT(L1.Accepted); S1Rinse := INT_TO_UINT(L1.Rinse); S1DOpen := BOOL_TO_UINT(L1.DOpen);
  S1DStalls := INT_TO_UINT(L1.DStalls); S1Hold := BOOL_TO_UINT(Hold1); S1NTrans := INT_TO_UINT(L1.NTrans);
  S1To1 := INT_TO_UINT(L1.TransTo[1]); S1St1 := INT_TO_UINT(L1.TransStep[1]); S1To2 := INT_TO_UINT(L1.TransTo[2]); S1St2 := INT_TO_UINT(L1.TransStep[2]);
  S1To3 := INT_TO_UINT(L1.TransTo[3]); S1St3 := INT_TO_UINT(L1.TransStep[3]); S1To4 := INT_TO_UINT(L1.TransTo[4]); S1St4 := INT_TO_UINT(L1.TransStep[4]);
  S1Charges := INT_TO_UINT(L1.Charges);
  S1AState := INT_TO_UINT(A1.State); S1BState := INT_TO_UINT(B1.State); S1ADones := INT_TO_UINT(A1.Dones); S1BDones := INT_TO_UINT(B1.Dones);
  S1APrimed := BOOL_TO_UINT(A1.Primed); S1BPrimed := BOOL_TO_UINT(B1.Primed);
  S2Phase := INT_TO_UINT(L2.Phase); S2Step := INT_TO_UINT(L2.StepNo); S2Released := INT_TO_UINT(L2.Released);
  S2Accepted := WORD_TO_UINT(L2.Accepted); S2Rinse := INT_TO_UINT(L2.Rinse); S2DOpen := BOOL_TO_UINT(L2.DOpen);
  S2DStalls := INT_TO_UINT(L2.DStalls); S2Hold := BOOL_TO_UINT(Hold2); S2NTrans := INT_TO_UINT(L2.NTrans);
  S2To1 := INT_TO_UINT(L2.TransTo[1]); S2St1 := INT_TO_UINT(L2.TransStep[1]); S2To2 := INT_TO_UINT(L2.TransTo[2]); S2St2 := INT_TO_UINT(L2.TransStep[2]);
  S2To3 := INT_TO_UINT(L2.TransTo[3]); S2St3 := INT_TO_UINT(L2.TransStep[3]); S2To4 := INT_TO_UINT(L2.TransTo[4]); S2St4 := INT_TO_UINT(L2.TransStep[4]);
  S2Charges := INT_TO_UINT(L2.Charges);
  S2AState := INT_TO_UINT(A2.State); S2BState := INT_TO_UINT(B2.State); S2ADones := INT_TO_UINT(A2.Dones); S2BDones := INT_TO_UINT(B2.Dones);
  S2APrimed := BOOL_TO_UINT(A2.Primed); S2BPrimed := BOOL_TO_UINT(B2.Primed);
  K1A := INT_TO_UINT(A1.LastKind); J1A := BOOL_TO_UINT(A1.LastRejected); O1A := INT_TO_UINT(A1.Opens);
  K1B := INT_TO_UINT(B1.LastKind); J1B := BOOL_TO_UINT(B1.LastRejected); O1B := INT_TO_UINT(B1.Opens);
  K2A := INT_TO_UINT(A2.LastKind); J2A := BOOL_TO_UINT(A2.LastRejected); O2A := INT_TO_UINT(A2.Opens);
  K2B := INT_TO_UINT(B2.LastKind); J2B := BOOL_TO_UINT(B2.LastRejected); O2B := INT_TO_UINT(B2.Opens);
  P1Share := LREAL_TO_LINT(L1.PlannedShare * 1099511627776.0); P1D := LREAL_TO_LINT(L1.HeelD * 1099511627776.0);
  P1B := LREAL_TO_LINT(L1.BatchB * 1099511627776.0); P1Target := LREAL_TO_LINT(L1.StockTarget * 1099511627776.0);
  P1HoldS := LREAL_TO_LINT(L1.HoldS * 1099511627776.0);
  P2Share := LREAL_TO_LINT(L2.PlannedShare * 1099511627776.0); P2D := LREAL_TO_LINT(L2.HeelD * 1099511627776.0);
  P2B := LREAL_TO_LINT(L2.BatchB * 1099511627776.0); P2Target := LREAL_TO_LINT(L2.StockTarget * 1099511627776.0);
  P2HoldS := LREAL_TO_LINT(L2.HoldS * 1099511627776.0);
  T1A := A1.LastOpenTick; W1A := LREAL_TO_LINT(A1.LastReportedKg * 1099511627776.0);
  T1B := B1.LastOpenTick; W1B := LREAL_TO_LINT(B1.LastReportedKg * 1099511627776.0);
  T2A := A2.LastOpenTick; W2A := LREAL_TO_LINT(A2.LastReportedKg * 1099511627776.0);
  T2B := B2.LastOpenTick; W2B := LREAL_TO_LINT(B2.LastReportedKg * 1099511627776.0);
  AllDone := BOOL_TO_UINT(DoneNow);
  ClockEcho := SimTick;
  Ack := Req;
END_IF;
END_PROGRAM

CONFIGURATION Config0
  RESOURCE Res0 ON PLC
    TASK MainTask(INTERVAL := T#10ms, PRIORITY := 1);
    PROGRAM Main WITH MainTask : WetLineControl;
  END_RESOURCE
END_CONFIGURATION
