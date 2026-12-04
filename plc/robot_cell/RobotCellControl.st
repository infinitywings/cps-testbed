(* IEC 61131-3 port of the robot-cell supervisor (sub-phase R2), executed by the pinned official OpenPLC Runtime v4.

   Template: setup/gen_cell_plc.py substitutes the frozen plan constants (dollar placeholders), the handling state codes (S-hash placeholders)
   and the Q502 state codes (PS-hash placeholders), and writes RobotCellControl.st. Codes and the register map are defined in
   sim/materialflow/cell_plc.py.

   Ported line by line from:
     Loading  <- sim/materialflow/handling.py HandlingControl + sim/materialflow/inspect_handling.py
     Unload   <- sim/materialflow/unloading.py UnloadControl
     Proof    <- sim/materialflow/q502.py ProofControl
     program  <- sim/materialflow/cell_control.py CellControl + the cycle driver's cell glue
                 (native_robot_cycle.py: fixture-parked test, proof request, proof reset between orders)
   Controller reservation books (transfers.ReceiverReservations) are kept only as far as they decide anything: the
   Q502 nest reservation gates a new pickup. Their records are written by the twin witness (declared in R2a).

   Req/Ack identify I/O transactions; the scan tick (1/600 s units, one scan = 30 ticks) is the only time base.
   A wall-clock scan without a new Req changes nothing. A missing or repeated tick latches the safe state.
   Measurements arrive as 2^-40 fixed point. Floating-point expressions keep the Python evaluation order. *)

FUNCTION LoadTimeout : LINT
  VAR_INPUT
    S : INT;
  END_VAR
  CASE S OF
    1: LoadTimeout := 7800;
    3: LoadTimeout := 6000;
    4: LoadTimeout := 6600;
    5: LoadTimeout := 4200;
    6: LoadTimeout := 5400;
    7: LoadTimeout := 6000;
    8: LoadTimeout := 6600;
    9: LoadTimeout := 6600;
    10: LoadTimeout := 4200;
    11: LoadTimeout := 4200;
    12: LoadTimeout := 6000;
  ELSE
    LoadTimeout := 4200;
  END_CASE;
END_FUNCTION

FUNCTION UnloadTimeout : LINT
  VAR_INPUT
    S : INT;
  END_VAR
  CASE S OF
    17: UnloadTimeout := 6600;
    18: UnloadTimeout := 6600;
    19: UnloadTimeout := 5400;
    20: UnloadTimeout := 5400;
    21: UnloadTimeout := 5400;
    22: UnloadTimeout := 5400;
    23: UnloadTimeout := 6000;
    24: UnloadTimeout := 6000;
    25: UnloadTimeout := 6600;
    26: UnloadTimeout := 6600;
    27: UnloadTimeout := 5400;
    28: UnloadTimeout := 5400;
    29: UnloadTimeout := 6000;
    30: UnloadTimeout := 6600;
    31: UnloadTimeout := 6600;
    32: UnloadTimeout := 4800;
  ELSE
    UnloadTimeout := 5400;
  END_CASE;
END_FUNCTION

FUNCTION_BLOCK Loading
  VAR_OUTPUT
    State : INT := 1;
    Item : INT := 0;
    Lane : INT := 0;
    Mass : LREAL := 0.0;
    HasMass : BOOL := FALSE;
    Since : LINT := -1;  (* -1 = None *)
    StateSince : LINT := 0;
    Jobs : INT := 0;
    Seq : INT := 0;
    Target : INT := 1001;
    QActive : BOOL := FALSE;  (* the Q502 nest reservation exists (receiver.by_item) *)
    FaultCode : INT := 0;
    FaultState : INT := 0;
    (* command of this scan *)
    CMotion : INT := 0;
    CGrip : INT := 1;
    (* message of this scan: 1 declare_pick, 2 robot_received *)
    MsgSeq : INT := 0;
    MsgOp : INT := 0;
    MsgItem : INT := 0;
    MsgLane : INT := 0;
    MsgJob : INT := 0;
  END_VAR

  METHOD PUBLIC GoTo : BOOL
    VAR_INPUT
      ToState : INT;
      Tick : LINT;
    END_VAR
    State := ToState; StateSince := Tick; Since := -1;
    GoTo := TRUE;
  END_METHOD

  METHOD PUBLIC Fault : BOOL
    VAR_INPUT
      Tick : LINT;
    END_VAR
    (* the only loading fault: phase_timeout:<state> *)
    FaultCode := 1; FaultState := State;
    GoTo(ToState := 16, Tick := Tick);
    Fault := TRUE;
  END_METHOD

  METHOD PUBLIC Stable : BOOL
    VAR_INPUT
      Cond : BOOL;
      Tick : LINT;
      Ticks : LINT;
    END_VAR
    IF Cond THEN
      IF Since < 0 THEN Since := Tick; END_IF;
    ELSE
      Since := -1;
    END_IF;
    Stable := Since >= 0 AND Tick - Since >= Ticks;
  END_METHOD

  METHOD PUBLIC Message : BOOL
    VAR_INPUT
      Op : INT;
    END_VAR
    Seq := Seq + 1;
    MsgSeq := Seq; MsgOp := Op; MsgItem := Item; MsgLane := Lane; MsgJob := Jobs;
    Message := TRUE;
  END_METHOD

  METHOD PUBLIC SetTarget : BOOL
    VAR_INPUT
      Code : INT;
    END_VAR
    Target := Code;
    SetTarget := TRUE;
  END_METHOD

  METHOD PUBLIC NextJob : BOOL
    VAR_INPUT
      Tick : LINT;
    END_VAR
    (* CellControl after a reported receipt: controller job state only *)
    GoTo(ToState := 2, Tick := Tick);
    Item := 0; Lane := 0; Mass := 0.0; HasMass := FALSE;
    NextJob := TRUE;
  END_METHOD

  METHOD PUBLIC Step : BOOL
    VAR_INPUT
      Tick : LINT;
      TokKind, TokState, TokItem : INT;
      MotionDone, JawsClosed, JawsOpen, SourceClear, QReady, QStopped : BOOL;
      GripLoad, QLoad : LREAL;
      QTag : INT;
      NReady : INT;
      ReadyCode : ARRAY[1..4] OF INT;
      ReadyGross : ARRAY[1..4] OF LREAL;
    END_VAR
    VAR
      Done : BOOL;
      K, Matches, Hit : INT;
      Dur : LINT;
    END_VAR
    MsgSeq := 0; MsgOp := 0; MsgItem := 0; MsgLane := 0; MsgJob := 0;
    IF State = 14 OR State = 15 THEN
      (* InspectHandlingControl: Q_SAFE motion and the wait for the proof *)
      IF State = 14 AND TokKind = 1 AND TokState = State AND TokItem = Item AND MotionDone THEN
        GoTo(ToState := 15, Tick := Tick);
      END_IF;
      IF State = 14 AND Tick - StateSince > 6600 THEN
        Fault(Tick := Tick);
      END_IF;
      IF State = 14 THEN CMotion := 14; ELSE CMotion := 0; END_IF;
      CGrip := 1;
      Step := TRUE;
      RETURN;
    END_IF;
    Done := MotionDone AND TokKind = 1 AND TokState = State AND TokItem = Item;
    IF State = 1 THEN
      IF Done THEN GoTo(ToState := 2, Tick := Tick); END_IF;
    ELSIF State = 2 THEN
      Matches := 0; Hit := 0;
      FOR K := 1 TO NReady DO
        IF ReadyCode[K] = Target THEN Matches := Matches + 1; Hit := K; END_IF;
      END_FOR;
      IF Matches = 1 AND QReady AND QTag = 0 AND NOT QActive THEN
        Item := ReadyCode[Hit]; Lane := Item / 1000; Mass := ReadyGross[Hit]; HasMass := TRUE;
        Jobs := Jobs + 1;
        GoTo(ToState := 3, Tick := Tick);
      END_IF;
    ELSIF State = 3 THEN
      IF Done THEN GoTo(ToState := 4, Tick := Tick); END_IF;
    ELSIF State = 4 THEN
      IF Done THEN GoTo(ToState := 5, Tick := Tick); END_IF;
    ELSIF State = 5 THEN
      IF JawsClosed AND Tick - StateSince >= 720 AND QReady AND QTag = 0 THEN
        QActive := TRUE;  (* grip and Q502 reservations, departed at once *)
        Message(Op := 1);
        GoTo(ToState := 6, Tick := Tick);
      END_IF;
    ELSIF State = 6 THEN
      IF Stable(Cond := Done AND SourceClear AND GripLoad >= 0.75 * Mass, Tick := Tick,
                Ticks := 120) THEN
        Message(Op := 2);
        GoTo(ToState := 7, Tick := Tick);
      END_IF;
    ELSIF State = 7 THEN
      IF Done THEN GoTo(ToState := 8, Tick := Tick); END_IF;
    ELSIF State = 8 THEN
      IF Done THEN GoTo(ToState := 9, Tick := Tick); END_IF;
    ELSIF State = 9 THEN
      IF Done AND QTag = Item AND QStopped AND QLoad >= 0.8 * Mass THEN
        GoTo(ToState := 10, Tick := Tick);
      END_IF;
    ELSIF State = 10 THEN
      IF Stable(Cond := QTag = Item AND QStopped AND QLoad >= 0.8 * Mass
                        AND ABS(GripLoad) < 0.1 * Mass,
                Tick := Tick, Ticks := 300) THEN
        GoTo(ToState := 11, Tick := Tick);
      END_IF;
    ELSIF State = 11 THEN
      IF JawsOpen AND ABS(GripLoad) < 0.1 * Mass THEN
        GoTo(ToState := 12, Tick := Tick);
      END_IF;
    ELSIF State = 12 THEN
      IF Done AND QTag = Item AND QStopped AND QLoad >= 0.8 * Mass THEN
        QActive := FALSE;  (* Q502 receiver claim frees the nest reservation *)
        GoTo(ToState := 13, Tick := Tick);
      END_IF;
    END_IF;
    IF State <> 2 AND State <> 13 AND State <> 16 THEN
      Dur := LoadTimeout(S := State);
      IF Tick - StateSince > Dur THEN Fault(Tick := Tick); END_IF;
    END_IF;
    IF State = 1 OR State = 3 OR State = 4 OR State = 6 OR State = 7 OR State = 8 OR State = 9 OR State = 12 THEN
      CMotion := State;
    ELSE
      CMotion := 0;
    END_IF;
    IF State = 1 OR State = 2 OR State = 3 OR State = 4 OR State = 11 OR State = 12 OR State = 13 THEN
      CGrip := 1;
    ELSIF State = 10 THEN
      CGrip := 3;
    ELSE
      CGrip := 2;
    END_IF;
    IF State = 13 THEN
      (* InspectHandlingControl: hand the body to the proof, then move to the safe pose *)
      GoTo(ToState := 14, Tick := Tick);
      CMotion := 14; CGrip := 1;
    END_IF;
    Step := TRUE;
  END_METHOD
END_FUNCTION_BLOCK

FUNCTION_BLOCK Unload
  VAR_OUTPUT
    State : INT := 2;
    Item : INT := 0;
    Lane : INT := 0;
    Route : INT := 0;  (* 1 GOOD, 2 REJECT *)
    Mass : LREAL := 0.0;
    Seq : INT := 0;
    StateSince : LINT := 0;
    StableSince : LINT := -1;
    Owner : INT := 0;  (* 1 Q502, 2 ROBOT, 3 route *)
    AwaitSeq : INT := 0;
    AwaitOp : INT := 0;
    FaultCode : INT := 0;
    FaultState : INT := 0;
    FaultReason : INT := 0;
    CMotion : INT := 0;
    CGrip : INT := 1;
    MsgSeq : INT := 0;
    MsgOp : INT := 0;  (* 1 reserve_original_body, 2 commit_robot_delivery *)
    (* S1 W1 (opt-in by dock_full_retry_s, as unloading.py S0-1N): a dock_full refusal holds the body in U_BIND and
       retries the reservation; -1 = not holding / no retry due *)
    DockFullSince : LINT := -1;
    RetryTick : LINT := -1;
  END_VAR

  METHOD PUBLIC GoTo : BOOL
    VAR_INPUT
      ToState : INT;
      Tick : LINT;
    END_VAR
    State := ToState; StateSince := Tick; StableSince := -1;
    GoTo := TRUE;
  END_METHOD

  METHOD PUBLIC Fault : BOOL
    VAR_INPUT
      Code : INT;
      Reason : INT;
      Tick : LINT;
    END_VAR
    FaultCode := Code; FaultReason := Reason;
    IF Code = 1 THEN FaultState := State; ELSE FaultState := 0; END_IF;
    GoTo(ToState := 34, Tick := Tick);
    Fault := TRUE;
  END_METHOD

  METHOD PUBLIC Stable : BOOL
    VAR_INPUT
      Cond : BOOL;
      Tick : LINT;
      Ticks : LINT;
    END_VAR
    IF Cond THEN
      IF StableSince < 0 THEN StableSince := Tick; END_IF;
    ELSE
      StableSince := -1;
    END_IF;
    Stable := StableSince >= 0 AND Tick - StableSince >= Ticks;
  END_METHOD

  METHOD PUBLIC Request : BOOL
    VAR_INPUT
      Op : INT;
    END_VAR
    Seq := Seq + 1;
    MsgSeq := Seq; MsgOp := Op; AwaitSeq := Seq; AwaitOp := Op;
    Request := TRUE;
  END_METHOD

  METHOD PUBLIC Start : BOOL
    VAR_INPUT
      NewItem, NewLane, NewRoute : INT;
      NewMass : LREAL;
      SequenceStart : INT;
      Tick : LINT;
    END_VAR
    (* a fresh UnloadControl(sequence_start=...) followed by start() *)
    State := 2; StateSince := 0; StableSince := -1; AwaitSeq := 0; AwaitOp := 0;
    FaultCode := 0; FaultState := 0; FaultReason := 0; Seq := SequenceStart; DockFullSince := -1; RetryTick := -1;
    Item := NewItem; Lane := NewLane; Route := NewRoute; Mass := NewMass; Owner := 1;
    GoTo(ToState := 17, Tick := Tick);
    Start := TRUE;
  END_METHOD

  METHOD PUBLIC Step : BOOL
    VAR_INPUT
      Tick : LINT;
      TokKind, TokState, TokItem : INT;
      MotionDone, JawsClosed, JawsOpen : BOOL;
      GripLoad, QLoad : LREAL;
      QTag : INT;
      ETag : INT;
      ELoad : LREAL;
      ERobotClear, EReleased, EStopped : BOOL;
      FixtureClear : BOOL;
      ClaimedItem : INT;
      NReplies : INT;
      ReplySeq, ReplyEpoch, ReplyReason : INT;
      ReplyAccepted : BOOL;
    END_VAR
    VAR
      Done, Clear : BOOL;
      Op : INT;
    END_VAR
    MsgSeq := 0; MsgOp := 0;
    IF State <> 2 AND State <> 33 AND State <> 34 AND NOT FixtureClear AND Owner = 1 THEN
      Fault(Code := 5, Reason := 0, Tick := Tick);
    END_IF;
    IF NReplies = 1 AND AwaitSeq <> 0 AND ReplyEpoch = 1 AND ReplySeq = AwaitSeq THEN
      IF NOT ReplyAccepted THEN
        IF FALSE AND ReplyReason = 13 AND AwaitOp = 1 AND State = 20 THEN
          (* back-pressure: hold the body on Q502 under the closed jaws and ask again later *)
          AwaitSeq := 0; AwaitOp := 0;
          IF DockFullSince < 0 THEN DockFullSince := Tick; END_IF;
          IF Tick - DockFullSince > 0 THEN
            Fault(Code := 8, Reason := 0, Tick := Tick);
          ELSE
            RetryTick := Tick + 0;
          END_IF;
        ELSE
          Fault(Code := 6, Reason := ReplyReason, Tick := Tick);
          AwaitSeq := 0; AwaitOp := 0;
        END_IF;
      ELSE
        Op := AwaitOp; AwaitSeq := 0; AwaitOp := 0;
        IF State = 20 AND Op = 1 THEN
          DockFullSince := -1; RetryTick := -1;
          Request(Op := 2);
          GoTo(ToState := 21, Tick := Tick);
        ELSIF State = 21 AND Op = 2 THEN
          GoTo(ToState := 22, Tick := Tick);
        END_IF;
      END_IF;
    END_IF;
    Done := MotionDone AND TokKind = 2 AND TokState = State AND TokItem = Item;
    IF State = 20 AND AwaitSeq = 0 AND RetryTick >= 0 AND Tick >= RetryTick THEN
      RetryTick := -1; Request(Op := 1); StateSince := Tick;
    END_IF;
    IF State = 17 THEN
      IF Done THEN GoTo(ToState := 18, Tick := Tick); END_IF;
    ELSIF State = 18 THEN
      IF Done THEN GoTo(ToState := 19, Tick := Tick); END_IF;
    ELSIF State = 19 THEN
      IF JawsClosed AND Tick - StateSince >= 720 AND QTag = Item
         AND QLoad >= 0.8 * Mass THEN
        Request(Op := 1);
        GoTo(ToState := 20, Tick := Tick);
      END_IF;
    ELSIF State = 22 THEN
      Clear := QTag = 0 AND ABS(QLoad) < 0.1 * Mass;
      IF Stable(Cond := Done AND Clear AND GripLoad >= 0.75 * Mass, Tick := Tick,
                Ticks := 120) THEN
        Owner := 2;
        GoTo(ToState := 23, Tick := Tick);
      END_IF;
    ELSIF State = 23 THEN
      IF Done THEN GoTo(ToState := 24, Tick := Tick); END_IF;
    ELSIF State = 24 THEN
      IF Done THEN GoTo(ToState := 25, Tick := Tick); END_IF;
    ELSIF State = 25 THEN
      IF Done THEN GoTo(ToState := 26, Tick := Tick); END_IF;
    ELSIF State = 26 THEN
      IF Done AND ETag = Item AND EStopped AND ELoad >= 0.8 * Mass THEN
        GoTo(ToState := 27, Tick := Tick);
      END_IF;
    ELSIF State = 27 THEN
      IF Stable(Cond := ETag = Item AND EStopped AND ELoad >= 0.8 * Mass
                        AND ABS(GripLoad) < 0.1 * Mass,
                Tick := Tick, Ticks := 300) THEN
        GoTo(ToState := 28, Tick := Tick);
      END_IF;
    ELSIF State = 28 THEN
      IF JawsOpen AND ETag = Item AND ELoad >= 0.8 * Mass
         AND ABS(GripLoad) < 0.1 * Mass THEN
        GoTo(ToState := 29, Tick := Tick);
      END_IF;
    ELSIF State = 29 THEN
      IF Done THEN
        IF TRUE THEN GoTo(ToState := 30, Tick := Tick);
        ELSE GoTo(ToState := 31, Tick := Tick); END_IF;
      END_IF;
    ELSIF State = 30 THEN
      IF Done THEN GoTo(ToState := 31, Tick := Tick); END_IF;
    ELSIF State = 31 THEN
      IF Done THEN GoTo(ToState := 32, Tick := Tick); END_IF;
    ELSIF State = 32 THEN
      IF ClaimedItem = Item AND ERobotClear AND EReleased THEN
        Owner := 3;
        GoTo(ToState := 33, Tick := Tick);
      END_IF;
    END_IF;
    IF State <> 2 AND State <> 33 AND State <> 34 THEN
      IF Tick - StateSince > UnloadTimeout(S := State) THEN Fault(Code := 1, Reason := 0, Tick := Tick); END_IF;
    END_IF;
    IF State = 17 OR State = 18 OR State = 22 OR State = 23 OR State = 24 OR State = 25 OR State = 26 OR State = 29 OR State = 30 OR State = 31 THEN
      CMotion := State;
    ELSE
      CMotion := 0;
    END_IF;
    IF State = 27 THEN
      CGrip := 3;
    ELSIF State = 2 OR State = 17 OR State = 18 OR State = 28 OR State = 29 OR State = 30 OR State = 31 OR State = 32 OR State = 33 THEN
      CGrip := 1;
    ELSE
      CGrip := 2;
    END_IF;
    Step := TRUE;
  END_METHOD
END_FUNCTION_BLOCK

FUNCTION_BLOCK Proof
  VAR_OUTPUT
    State : INT := 1;
    Item : INT := 0;
    Lid : INT := 0;
    Gross : LREAL := 0.0;
    HasGross : BOOL := FALSE;
    StateSince : LINT := 0;
    StableSince : LINT := -1;
    ProofSince : LINT := -1;
    BaseX, BaseY, BaseZ, BaseLid : LREAL := 0.0;
    HasBase : BOOL := FALSE;
    Verdict : INT := 0;  (* 1 PASS, 2 REJECT, 3 INDETERMINATE *)
    Reason : INT := 0;
    QualifiedSince : LINT := -1;
    HoldSamples : INT := 0;
    ForceMin, ForceMax : LREAL := 0.0;
    MaxRel : LREAL := 0.0;
    ScrapReserved : BOOL := FALSE;
    DockTarget : LREAL := -0.35;
    ScrapBefore : INT := -1;
    ScrapSince : LINT := -1;
    ImageScrap : INT := 0;
    (* S1 W1 (Q502 v9, opt-in by maximum_recoverable_lid_offset_y_m): the lid tag lies beyond the seated domain but
       within the recoverable one; this job may still REJECT on separation but never PASS *)
    OutsideSeated : BOOL := FALSE;
    (* command *)
    CClamp, CDock, CLower, CHooks, CHoldAll, CCoarseTarget : BOOL;
    CFine : INT := 1;  (* 1 HOME 2 SEEK 3 FORCE 4 HOLD *)
    CPull : LREAL := 0.0;
  END_VAR

  METHOD PUBLIC Reset : BOOL
    (* a fresh ProofControl(proof_plan) *)
    State := 1; Item := 0; Lid := 0; Gross := 0.0; HasGross := FALSE; StateSince := 0; StableSince := -1;
    ProofSince := -1; BaseX := 0.0; BaseY := 0.0; BaseZ := 0.0; BaseLid := 0.0; HasBase := FALSE; Verdict := 0;
    Reason := 0; QualifiedSince := -1; HoldSamples := 0; ForceMin := 0.0; ForceMax := 0.0; MaxRel := 0.0;
    ScrapReserved := FALSE; DockTarget := -0.35; ScrapBefore := -1; ScrapSince := -1; ImageScrap := 0;
    OutsideSeated := FALSE;
    Reset := TRUE;
  END_METHOD

  METHOD PUBLIC GoTo : BOOL
    VAR_INPUT
      ToState : INT;
      Tick : LINT;
    END_VAR
    State := ToState; StateSince := Tick; StableSince := -1;
    GoTo := TRUE;
  END_METHOD

  METHOD PUBLIC Finish : BOOL
    VAR_INPUT
      V : INT;
      R : INT;
      Tick : LINT;
    END_VAR
    Verdict := V; Reason := R;
    IF V = 1 THEN
      GoTo(ToState := 8, Tick := Tick);
    ELSIF V = 2 AND TRUE AND State = 7 THEN
      ScrapBefore := ImageScrap;
      GoTo(ToState := 15, Tick := Tick);
    ELSE
      GoTo(ToState := 14, Tick := Tick);
    END_IF;
    Finish := TRUE;
  END_METHOD

  METHOD PUBLIC Step : BOOL
    VAR_INPUT
      Tick : LINT;
      Request : INT;
      ReportedGross : LREAL;
      HasReported : BOOL;
      BodyTag, LidTag : INT;
      RobotClear : BOOL;
      BodyX, BodyY, BodyZ, BodySpeed, DeckLoad, LidRelZ, LidGap : LREAL;
      Contact1, Contact2, Stroke1, Stroke2 : LREAL;
      GantryY, CoarseZ, FineZ, FineVel : LREAL;
      Hook1, Hook2, LidPull : LREAL;
      ScrapCount : INT;
      LidPresent : BOOL;
      LX, LY, LZ : LREAL;
    END_VAR
    VAR
      Active, Stab, Qualified, Landed : BOOL;
      TargetY, Relative, Shift, Timeout, Ramp : LREAL;
      DX, DY, DZ : LREAL;
      TimeoutTicks : LINT;
      HookMax, ClampMax : LREAL;
    END_VAR
    ImageScrap := ScrapCount;
    Active := State <> 1 AND State <> 13 AND State <> 14;
    IF Active AND (NOT RobotClear OR BodyTag <> Item) THEN
      Finish(V := 3, R := 1, Tick := Tick);
    END_IF;
    IF State = 1 AND Request <> 0 THEN
      IF NOT HasReported OR ReportedGross < 0.5 THEN
        Item := Request;
        Finish(V := 3, R := 2, Tick := Tick);
      ELSIF RobotClear AND BodyTag = Request AND LidTag <> 0 AND ABS(LidGap) <= 0.0003
            AND DeckLoad >= 0.8 * ReportedGross AND ScrapCount < 3 THEN
        Item := Request; Lid := LidTag; Gross := ReportedGross; HasGross := TRUE;
        ScrapReserved := TRUE;
        GoTo(ToState := 2, Tick := Tick);
      END_IF;
    ELSIF State = 2 THEN
      IF Contact1 <= Contact2 THEN Stab := Contact1 >= 0.4; ELSE Stab := Contact2 >= 0.4; END_IF;
      Stab := Stab AND BodySpeed <= 0.01;
      IF Stab THEN
        IF StableSince < 0 THEN StableSince := Tick; END_IF;
      ELSE
        StableSince := -1;
      END_IF;
      IF StableSince >= 0 AND Tick - StableSince >= 180 THEN
        BaseX := BodyX; BaseY := BodyY; BaseZ := BodyZ; BaseLid := LidRelZ; HasBase := TRUE;
        IF TRUE THEN
          TargetY := BodyY;
          IF TRUE THEN
            IF LidPresent AND NOT (ABS(LY - BodyY) > 0.00135) THEN
              TargetY := LY;
            ELSIF FALSE AND LidPresent AND NOT (ABS(LY - BodyY) > 0.0) THEN
              OutsideSeated := TRUE; TargetY := LY;
            ELSE
              Finish(V := 3, R := 3, Tick := Tick);
            END_IF;
          END_IF;
          DockTarget := TargetY - 0.6;
        END_IF;
        IF State <> 14 THEN
          IF ABS(DockTarget + 0.35) > 0.0100000001 THEN
            Finish(V := 3, R := 4, Tick := Tick);
          ELSE
            GoTo(ToState := 3, Tick := Tick);
          END_IF;
        END_IF;
      END_IF;
    ELSIF State = 3 THEN
      IF ABS(GantryY - DockTarget) < 0.001 THEN GoTo(ToState := 4, Tick := Tick); END_IF;
    ELSIF State = 4 THEN
      IF ABS(CoarseZ - -0.6200000000000001) < 0.001 THEN GoTo(ToState := 5, Tick := Tick); END_IF;
    ELSIF State = 5 THEN
      IF ABS(Hook1 - 0.013999999999999999) < 0.001 AND ABS(Hook2 - 0.013999999999999999) < 0.001 THEN
        GoTo(ToState := 6, Tick := Tick);
      END_IF;
    ELSIF State = 6 THEN
      IF LidPull >= 0.05 THEN
        ProofSince := Tick;
        GoTo(ToState := 7, Tick := Tick);
      END_IF;
    ELSIF State = 7 THEN
      Relative := ABS(LidRelZ - BaseLid);
      IF Relative > MaxRel THEN MaxRel := Relative; END_IF;
      DX := BodyX - BaseX; DY := BodyY - BaseY; DZ := BodyZ - BaseZ;
      Shift := SQRT(DX * DX + DY * DY + DZ * DZ);
      IF Shift > 0.001 OR DeckLoad < 0.35 * Gross THEN
        Finish(V := 3, R := 5, Tick := Tick);
      ELSIF LidTag <> Lid OR Relative > 0.0005 OR LidGap > 0.0005 THEN
        Finish(V := 2, R := 6, Tick := Tick);
      ELSIF FineZ >= 0.0058000000000000005 THEN
        Finish(V := 3, R := 7, Tick := Tick);
      ELSE
        Qualified := ABS(LidPull - 2.0) <= 0.15 AND ABS(FineVel) <= 0.001
                     AND BodySpeed <= 0.01;
        IF Qualified THEN
          IF QualifiedSince < 0 THEN
            QualifiedSince := Tick; HoldSamples := 0;
          END_IF;
          IF HoldSamples = 0 THEN
            ForceMin := LidPull; ForceMax := LidPull;
          ELSE
            IF LidPull < ForceMin THEN ForceMin := LidPull; END_IF;
            IF LidPull > ForceMax THEN ForceMax := LidPull; END_IF;
          END_IF;
          HoldSamples := HoldSamples + 1;
          IF Tick - QualifiedSince >= 600 THEN
            IF OutsideSeated THEN Finish(V := 3, R := 9, Tick := Tick);
            ELSE Finish(V := 1, R := 8, Tick := Tick); END_IF;
          END_IF;
        ELSE
          QualifiedSince := -1;
        END_IF;
      END_IF;
    ELSIF State = 8 THEN
      IF ABS(FineZ) < 0.0002 THEN GoTo(ToState := 9, Tick := Tick); END_IF;
    ELSIF State = 9 THEN
      IF Hook1 >= Hook2 THEN HookMax := Hook1; ELSE HookMax := Hook2; END_IF;
      IF HookMax < 0.001 THEN GoTo(ToState := 10, Tick := Tick); END_IF;
    ELSIF State = 10 THEN
      IF ABS(CoarseZ) < 0.001 THEN GoTo(ToState := 11, Tick := Tick); END_IF;
    ELSIF State = 11 THEN
      IF ABS(GantryY) < 0.001 THEN GoTo(ToState := 12, Tick := Tick); END_IF;
    ELSIF State = 15 THEN
      IF ABS(CoarseZ) < 0.001 AND ABS(FineZ) < 0.0002 THEN
        GoTo(ToState := 16, Tick := Tick);
      END_IF;
    ELSIF State = 16 THEN
      IF ABS(GantryY) < 0.001 THEN GoTo(ToState := 17, Tick := Tick); END_IF;
    ELSIF State = 17 THEN
      IF ABS(CoarseZ - -0.575) < 0.001 THEN GoTo(ToState := 18, Tick := Tick); END_IF;
    ELSIF State = 18 THEN
      IF ABS(Hook1) >= ABS(Hook2) THEN HookMax := ABS(Hook1); ELSE HookMax := ABS(Hook2); END_IF;
      Landed := HookMax < 0.001 AND ScrapCount >= ScrapBefore + 1;
      IF Landed THEN
        IF ScrapSince < 0 THEN ScrapSince := Tick; END_IF;
      ELSE
        ScrapSince := -1;
      END_IF;
      IF ScrapSince >= 0 AND Tick - ScrapSince >= 300 THEN
        GoTo(ToState := 19, Tick := Tick);
      END_IF;
    ELSIF State = 19 THEN
      IF ABS(CoarseZ) < 0.001 THEN GoTo(ToState := 12, Tick := Tick); END_IF;
    ELSIF State = 12 THEN
      IF Stroke1 >= Stroke2 THEN ClampMax := Stroke1; ELSE ClampMax := Stroke2; END_IF;
      IF ClampMax < 0.001 THEN
        ScrapReserved := FALSE;
        GoTo(ToState := 13, Tick := Tick);
      END_IF;
    END_IF;
    IF State <> 1 AND State <> 13 AND State <> 14 THEN
      IF State = 6 THEN TimeoutTicks := 4800;
      ELSIF State = 7 THEN TimeoutTicks := 7200;
      ELSE TimeoutTicks := 10800; END_IF;
      IF Tick - StateSince > TimeoutTicks THEN
        IF State >= 15 THEN Finish(V := 3, R := 200 + State, Tick := Tick);
        ELSE Finish(V := 3, R := 100 + State, Tick := Tick); END_IF;
      END_IF;
    END_IF;
    CClamp := State <> 1 AND State <> 12 AND State <> 13;
    CDock := State = 3 OR State = 4 OR State = 5 OR State = 6 OR State = 7
             OR State = 8 OR State = 9 OR State = 10 OR State = 15;
    CLower := State = 4 OR State = 5 OR State = 6 OR State = 7 OR State = 8
              OR State = 9 OR State = 17 OR State = 18;
    CHooks := State = 5 OR State = 6 OR State = 7 OR State = 8 OR State = 14
              OR State = 15 OR State = 16 OR State = 17;
    IF State = 6 THEN CFine := 2;
    ELSIF State = 7 THEN CFine := 3;
    ELSIF State = 14 THEN CFine := 4;
    ELSE CFine := 1; END_IF;
    IF State = 7 THEN
      Ramp := LINT_TO_LREAL(Tick - ProofSince) / 600.0;
      IF NOT (Ramp > 0.0) THEN Ramp := 0.0; END_IF;
      Ramp := Ramp * 1.0;
      IF Ramp < 2.0 THEN CPull := Ramp; ELSE CPull := 2.0; END_IF;
    ELSE
      CPull := 0.0;
    END_IF;
    CHoldAll := State = 14;
    CCoarseTarget := State = 17 OR State = 18;
    Step := TRUE;
  END_METHOD
END_FUNCTION_BLOCK

PROGRAM RobotCellControl
VAR
  Req AT %IW0 : UINT;
  Flags AT %IW1 : UINT;
  ITokKind AT %IW2 : UINT; ITokState AT %IW3 : UINT; ITokItem AT %IW4 : UINT;
  IQTag AT %IW5 : UINT; IBodyTag AT %IW6 : UINT; ILidTag AT %IW7 : UINT; IScrap AT %IW8 : UINT;
  IEntryTagG AT %IW9 : UINT; IEntryTagR AT %IW10 : UINT; INReady AT %IW11 : UINT;
  IReady1 AT %IW12 : UINT; IReady2 AT %IW13 : UINT; IReady3 AT %IW14 : UINT; IReady4 AT %IW15 : UINT;
  IClaimed1 AT %IW16 : UINT; IClaimed2 AT %IW17 : UINT; IClaimed3 AT %IW18 : UINT; IClaimed4 AT %IW19 : UINT;
  IOutSeq AT %IW20 : UINT; IOutAccepted AT %IW21 : UINT; IOutReason AT %IW22 : UINT; IOutEpoch AT %IW23 : UINT;
  IInSeq AT %IW24 : UINT; IInAccepted AT %IW25 : UINT; IInReason AT %IW26 : UINT;
  INOut AT %IW27 : UINT; INIn AT %IW28 : UINT;
  SimTick AT %IL0 : LINT;
  IGross1 AT %IL1 : LINT; IGross2 AT %IL2 : LINT; IGross3 AT %IL3 : LINT; IGross4 AT %IL4 : LINT;
  IGripLoad AT %IL5 : LINT; IQLoad AT %IL6 : LINT;
  IBodyX AT %IL7 : LINT; IBodyY AT %IL8 : LINT; IBodyZ AT %IL9 : LINT; IBodySpeed AT %IL10 : LINT; IDeck AT %IL11 : LINT;
  ILidRel AT %IL12 : LINT; ILidGap AT %IL13 : LINT; IC1 AT %IL14 : LINT; IC2 AT %IL15 : LINT;
  IS1 AT %IL16 : LINT; IS2 AT %IL17 : LINT; IGantry AT %IL18 : LINT; ICoarse AT %IL19 : LINT; IFine AT %IL20 : LINT;
  IFineVel AT %IL21 : LINT; IH1 AT %IL22 : LINT; IH2 AT %IL23 : LINT; IPull AT %IL24 : LINT;
  ILX AT %IL25 : LINT; ILY AT %IL26 : LINT; ILZ AT %IL27 : LINT; IELoadG AT %IL28 : LINT; IELoadR AT %IL29 : LINT;

  Ack AT %QW0 : UINT; SafeLatched AT %QW1 : UINT; ClockFault AT %QW2 : UINT; QMode AT %QW3 : UINT;
  QCmdState AT %QW4 : UINT; QCmdItem AT %QW5 : UINT; QCmdLane AT %QW6 : UINT; QCmdRoute AT %QW7 : UINT;
  QCmdMotion AT %QW8 : UINT; QTokKind AT %QW9 : UINT; QTokState AT %QW10 : UINT; QTokItem AT %QW11 : UINT;
  QGrip AT %QW12 : UINT; QFaultCode AT %QW13 : UINT; QFaultState AT %QW14 : UINT; QFaultReason AT %QW15 : UINT;
  QProofBits AT %QW16 : UINT; QFine AT %QW17 : UINT; QProofState AT %QW18 : UINT;
  QInSeq AT %QW20 : UINT; QInOp AT %QW21 : UINT; QInItem AT %QW22 : UINT; QInLane AT %QW23 : UINT; QInJob AT %QW24 : UINT;
  QOutSeq AT %QW25 : UINT; QOutOp AT %QW26 : UINT; QOutItem AT %QW27 : UINT; QOutRoute AT %QW28 : UINT;
  QLoadState AT %QW30 : UINT; QLoadItem AT %QW31 : UINT; QLoadLane AT %QW32 : UINT; QJobs AT %QW33 : UINT;
  QLoadSeq AT %QW34 : UINT; QQActive AT %QW35 : UINT; QTarget AT %QW36 : UINT; QNextLane AT %QW37 : UINT;
  QResetNeeded AT %QW38 : UINT; QNCompleted AT %QW39 : UINT;
  QCompleted1 AT %QW40 : UINT; QCompleted2 AT %QW41 : UINT; QCompleted3 AT %QW42 : UINT; QCompleted4 AT %QW43 : UINT;
  QNextSequence AT %QW44 : UINT; QUnloadState AT %QW45 : UINT; QUnloadItem AT %QW46 : UINT; QUnloadRoute AT %QW47 : UINT;
  QUnloadSeq AT %QW48 : UINT; QAwaitSeq AT %QW49 : UINT; QAwaitOp AT %QW50 : UINT; QUnloadOwner AT %QW51 : UINT;
  QProofItem AT %QW52 : UINT; QProofLid AT %QW53 : UINT; QVerdict AT %QW54 : UINT; QProofReason AT %QW55 : UINT;
  QHoldSamples AT %QW56 : UINT; QScrapReserved AT %QW57 : UINT; QScrapBefore AT %QW58 : UINT; QProofResets AT %QW59 : UINT;
  QCellFaultCode AT %QW60 : UINT; QCellFaultState AT %QW61 : UINT; QCellFaultReason AT %QW62 : UINT;
  QLoadFaultCode AT %QW63 : UINT;
  ClockEcho AT %QL0 : LINT; QGantryTarget AT %QL1 : LINT; QPullTarget AT %QL2 : LINT; QOutGross AT %QL3 : LINT;
  QLoadMass AT %QL4 : LINT; QProofGross AT %QL5 : LINT; QForceMin AT %QL6 : LINT; QForceMax AT %QL7 : LINT;
  QMaxRel AT %QL8 : LINT; QQualifiedSince AT %QL9 : LINT; QProofSince AT %QL10 : LINT; QLoadStateSince AT %QL11 : LINT;
  QUnloadStateSince AT %QL12 : LINT; QProofStateSince AT %QL13 : LINT; QLoadSince AT %QL14 : LINT;
  QUnloadStableSince AT %QL15 : LINT; QProofStableSince AT %QL16 : LINT; QScrapSince AT %QL17 : LINT;
  QBaseLid AT %QL18 : LINT; QBaseX AT %QL19 : LINT; QBaseY AT %QL20 : LINT; QBaseZ AT %QL21 : LINT;
  QLoadFaultState AT %QL22 : LINT; QLoadFaultReason AT %QL23 : LINT;

  L : Loading;
  U : Unload;
  P : Proof;
  Started : BOOL := FALSE;
  LastTick : LINT := 0;
  Latched : BOOL := FALSE;
  Mode : INT := 1;  (* 1 LOAD, 2 UNLOAD, 3 COMPLETE *)
  UnloadExists : BOOL := FALSE;
  NextLane : INT := 1;
  ResetNeeded : BOOL := FALSE;
  NCompleted : INT := 0;
  Completed : ARRAY[1..4] OF INT;
  NextSequence : INT := 0;
  ProofResets : INT := 0;
  CellFault, CellFaultState, CellFaultReason : INT := 0;
  FirstReady : ARRAY[0..1999] OF LINT;
  FirstReadySet : ARRAY[0..1999] OF BOOL;
  (* scan image *)
  Tick : LINT;
  F : WORD;
  Ready : ARRAY[1..4] OF INT;
  Gross : ARRAY[1..4] OF LREAL;
  Claimed : ARRAY[1..4] OF INT;
  NReady, K, J, Best, Idx, Preferred, Candidates, Route, Claim : INT;
  GripLoad, QLoad, BodyX, BodyY, BodyZ, BodySpeed, Deck, LidRel, LidGap, C1, C2, S1, S2 : LREAL;
  Gantry, Coarse, Fine, FineVel, H1, H2, Pull, LX, LY, LZ, ELoadG, ELoadR, HMax, SMax : LREAL;
  Parked, Hold, InCompleted, Use : BOOL;
  ProofReq : INT;
  (* command of this scan *)
  CState, CItem, CLane, CRoute, CMotion, CTokKind, CTokState, CTokItem, CGrip, CFCode, CFState, CFReason : INT;
  InSeq, InOp, InItem, InLane, InJob, OutSeq, OutOp, OutItem, OutRoute : INT;
  OutGross : LREAL;
END_VAR

IF Req <> Ack THEN
  Tick := SimTick;
  IF Started AND Tick <> LastTick + 30 THEN
    (* A missing or repeated scan tick latches the safe state; it is never re-synchronised silently. *)
    Latched := TRUE; ClockFault := 1;
  END_IF;
  IF INReady > 4 OR INOut > 1 OR INIn > 1 THEN
    Latched := TRUE; ClockFault := 2;
  END_IF;
  Started := TRUE; LastTick := Tick;
  InSeq := 0; InOp := 0; InItem := 0; InLane := 0; InJob := 0; OutSeq := 0; OutOp := 0; OutItem := 0; OutRoute := 0;
  OutGross := 0.0;
  IF NOT Latched THEN
    F := UINT_TO_WORD(Flags);
    NReady := UINT_TO_INT(INReady);
    Ready[1] := UINT_TO_INT(IReady1); Ready[2] := UINT_TO_INT(IReady2); Ready[3] := UINT_TO_INT(IReady3); Ready[4] := UINT_TO_INT(IReady4);
    Gross[1] := LINT_TO_LREAL(IGross1) * 9.094947017729282E-13; Gross[2] := LINT_TO_LREAL(IGross2) * 9.094947017729282E-13;
    Gross[3] := LINT_TO_LREAL(IGross3) * 9.094947017729282E-13; Gross[4] := LINT_TO_LREAL(IGross4) * 9.094947017729282E-13;
    Claimed[1] := UINT_TO_INT(IClaimed1); Claimed[2] := UINT_TO_INT(IClaimed2); Claimed[3] := UINT_TO_INT(IClaimed3); Claimed[4] := UINT_TO_INT(IClaimed4);
    GripLoad := LINT_TO_LREAL(IGripLoad) * 9.094947017729282E-13; QLoad := LINT_TO_LREAL(IQLoad) * 9.094947017729282E-13;
    BodyX := LINT_TO_LREAL(IBodyX) * 9.094947017729282E-13; BodyY := LINT_TO_LREAL(IBodyY) * 9.094947017729282E-13;
    BodyZ := LINT_TO_LREAL(IBodyZ) * 9.094947017729282E-13; BodySpeed := LINT_TO_LREAL(IBodySpeed) * 9.094947017729282E-13;
    Deck := LINT_TO_LREAL(IDeck) * 9.094947017729282E-13; LidRel := LINT_TO_LREAL(ILidRel) * 9.094947017729282E-13;
    LidGap := LINT_TO_LREAL(ILidGap) * 9.094947017729282E-13; C1 := LINT_TO_LREAL(IC1) * 9.094947017729282E-13;
    C2 := LINT_TO_LREAL(IC2) * 9.094947017729282E-13; S1 := LINT_TO_LREAL(IS1) * 9.094947017729282E-13;
    S2 := LINT_TO_LREAL(IS2) * 9.094947017729282E-13; Gantry := LINT_TO_LREAL(IGantry) * 9.094947017729282E-13;
    Coarse := LINT_TO_LREAL(ICoarse) * 9.094947017729282E-13; Fine := LINT_TO_LREAL(IFine) * 9.094947017729282E-13;
    FineVel := LINT_TO_LREAL(IFineVel) * 9.094947017729282E-13; H1 := LINT_TO_LREAL(IH1) * 9.094947017729282E-13;
    H2 := LINT_TO_LREAL(IH2) * 9.094947017729282E-13; Pull := LINT_TO_LREAL(IPull) * 9.094947017729282E-13;
    LX := LINT_TO_LREAL(ILX) * 9.094947017729282E-13; LY := LINT_TO_LREAL(ILY) * 9.094947017729282E-13;
    LZ := LINT_TO_LREAL(ILZ) * 9.094947017729282E-13;
    ELoadG := LINT_TO_LREAL(IELoadG) * 9.094947017729282E-13; ELoadR := LINT_TO_LREAL(IELoadR) * 9.094947017729282E-13;

    (* cell_control.fixture_is_parked *)
    IF H1 >= H2 THEN HMax := H1; ELSE HMax := H2; END_IF;
    IF S1 >= S2 THEN SMax := S1; ELSE SMax := S2; END_IF;
    Parked := ABS(Gantry) < 0.001 AND ABS(Coarse) < 0.001 AND ABS(Fine) < 0.0002
              AND HMax < 0.001 AND SMax < 0.001;
    (* driver glue: a fresh proof controller for the next order *)
    IF ResetNeeded AND IBodyTag = 0 AND Parked AND P.State = 13 THEN
      P.Reset(); ProofResets := ProofResets + 1;
    END_IF;
    (* driver glue: the proof request uses the cell state before this scan's cell step *)
    ProofReq := 0;
    IF CellFault = 0 AND Mode = 1 AND L.State = 15 THEN ProofReq := L.Item; END_IF;
    P.Step(Tick := Tick, Request := ProofReq, ReportedGross := L.Mass, HasReported := L.HasMass,
           BodyTag := UINT_TO_INT(IBodyTag), LidTag := UINT_TO_INT(ILidTag), RobotClear := (F AND WORD#16#40) <> 0,
           BodyX := BodyX, BodyY := BodyY, BodyZ := BodyZ, BodySpeed := BodySpeed, DeckLoad := Deck, LidRelZ := LidRel, LidGap := LidGap,
           Contact1 := C1, Contact2 := C2, Stroke1 := S1, Stroke2 := S2, GantryY := Gantry, CoarseZ := Coarse,
           FineZ := Fine, FineVel := FineVel, Hook1 := H1, Hook2 := H2, LidPull := Pull,
           ScrapCount := UINT_TO_INT(IScrap), LidPresent := (F AND WORD#16#80) <> 0, LX := LX, LY := LY, LZ := LZ);
    (* driver glue: the outbound receiver claim of the current unloading job *)
    Claim := 0;
    IF UnloadExists THEN
      FOR K := 1 TO 4 DO
        IF Claimed[K] <> 0 AND Claimed[K] = U.Item THEN Claim := U.Item; END_IF;
      END_FOR;
    END_IF;
    (* declared timing: an inbound-transport denial faults the cell one scan later, before the cell step *)
    IF INIn = 1 AND IInAccepted = 0 AND CellFault = 0 THEN
      CellFault := 4; CellFaultState := 0; CellFaultReason := UINT_TO_INT(IInReason);
    END_IF;

    (* CellControl.step *)
    Hold := FALSE;
    IF CellFault <> 0 OR Mode = 3 THEN
      Hold := TRUE;
    ELSE
      IF Mode = 1 THEN
        IF ResetNeeded THEN
          IF P.State <> 1 THEN Hold := TRUE; ELSE ResetNeeded := FALSE; END_IF;
        END_IF;
        IF NOT Hold THEN
          IF L.State = 2 THEN
            (* CellControl._select *)
            FOR K := 1 TO NReady DO
              Idx := (Ready[K] / 1000 - 1) * 1000 + (Ready[K] MOD 1000) - 1;
              IF NOT FirstReadySet[Idx] THEN FirstReadySet[Idx] := TRUE; FirstReady[Idx] := Tick; END_IF;
            END_FOR;
            Preferred := 0; Candidates := 0;
            FOR K := 1 TO NReady DO
              InCompleted := FALSE;
              FOR J := 1 TO NCompleted DO
                IF Completed[J] = Ready[K] THEN InCompleted := TRUE; END_IF;
              END_FOR;
              IF NOT InCompleted THEN
                Candidates := Candidates + 1;
                IF Ready[K] / 1000 = NextLane THEN Preferred := Preferred + 1; END_IF;
              END_IF;
            END_FOR;
            Best := 0;
            FOR K := 1 TO NReady DO
              InCompleted := FALSE;
              FOR J := 1 TO NCompleted DO
                IF Completed[J] = Ready[K] THEN InCompleted := TRUE; END_IF;
              END_FOR;
              Use := NOT InCompleted AND (Preferred = 0 OR Ready[K] / 1000 = NextLane);
              IF Use THEN
                IF Best = 0 THEN
                  Best := K;
                ELSE
                  Idx := (Ready[K] / 1000 - 1) * 1000 + (Ready[K] MOD 1000) - 1;
                  J := (Ready[Best] / 1000 - 1) * 1000 + (Ready[Best] MOD 1000) - 1;
                  IF FirstReady[Idx] < FirstReady[J] OR (FirstReady[Idx] = FirstReady[J] AND Ready[K] < Ready[Best]) THEN
                    Best := K;
                  END_IF;
                END_IF;
              END_IF;
            END_FOR;
            IF Best <> 0 THEN L.SetTarget(Code := Ready[Best]); END_IF;
          END_IF;
          L.Step(Tick := Tick, TokKind := UINT_TO_INT(ITokKind), TokState := UINT_TO_INT(ITokState),
                 TokItem := UINT_TO_INT(ITokItem), MotionDone := (F AND WORD#16#1) <> 0,
                 JawsClosed := (F AND WORD#16#2) <> 0, JawsOpen := (F AND WORD#16#4) <> 0,
                 SourceClear := (F AND WORD#16#8) <> 0, QReady := (F AND WORD#16#10) <> 0,
                 QStopped := (F AND WORD#16#20) <> 0, GripLoad := GripLoad, QLoad := QLoad,
                 QTag := UINT_TO_INT(IQTag), NReady := NReady, ReadyCode := Ready, ReadyGross := Gross);
          InSeq := L.MsgSeq; InOp := L.MsgOp; InItem := L.MsgItem; InLane := L.MsgLane; InJob := L.MsgJob;
          CState := L.State; CItem := L.Item; CLane := L.Lane; CRoute := 0; CMotion := L.CMotion;
          CTokKind := 1; CTokState := L.State; CTokItem := L.Item; CGrip := L.CGrip;
          CFCode := L.FaultCode; CFState := L.FaultState; CFReason := 0;
          IF L.State = 15 AND P.State = 13 AND Parked THEN
            IF P.Item <> L.Item THEN
              CellFault := 2; Hold := TRUE;
            ELSE
              Route := 0;
              IF P.Verdict = 1 THEN Route := 1; ELSIF P.Verdict = 2 THEN Route := 2; END_IF;
              IF Route = 0 THEN
                CellFault := 3; Hold := TRUE;
              ELSE
                U.Start(NewItem := L.Item, NewLane := L.Lane, NewRoute := Route, NewMass := L.Mass,
                        SequenceStart := NextSequence, Tick := Tick);
                UnloadExists := TRUE;
                Mode := 2;
              END_IF;
            END_IF;
          END_IF;
        END_IF;
      END_IF;
      IF NOT Hold AND Mode = 2 THEN
        IF U.Route = 1 THEN
          U.Step(Tick := Tick, TokKind := UINT_TO_INT(ITokKind), TokState := UINT_TO_INT(ITokState),
                 TokItem := UINT_TO_INT(ITokItem), MotionDone := (F AND WORD#16#1) <> 0,
                 JawsClosed := (F AND WORD#16#2) <> 0, JawsOpen := (F AND WORD#16#4) <> 0, GripLoad := GripLoad,
                 QLoad := QLoad, QTag := UINT_TO_INT(IQTag), ETag := UINT_TO_INT(IEntryTagG), ELoad := ELoadG,
                 ERobotClear := (F AND WORD#16#100) <> 0, EReleased := (F AND WORD#16#200) <> 0,
                 EStopped := (F AND WORD#16#400) <> 0, FixtureClear := Parked, ClaimedItem := Claim,
                 NReplies := UINT_TO_INT(INOut), ReplySeq := UINT_TO_INT(IOutSeq), ReplyEpoch := UINT_TO_INT(IOutEpoch),
                 ReplyReason := UINT_TO_INT(IOutReason), ReplyAccepted := IOutAccepted <> 0);
        ELSE
          U.Step(Tick := Tick, TokKind := UINT_TO_INT(ITokKind), TokState := UINT_TO_INT(ITokState),
                 TokItem := UINT_TO_INT(ITokItem), MotionDone := (F AND WORD#16#1) <> 0,
                 JawsClosed := (F AND WORD#16#2) <> 0, JawsOpen := (F AND WORD#16#4) <> 0, GripLoad := GripLoad,
                 QLoad := QLoad, QTag := UINT_TO_INT(IQTag), ETag := UINT_TO_INT(IEntryTagR), ELoad := ELoadR,
                 ERobotClear := (F AND WORD#16#800) <> 0, EReleased := (F AND WORD#16#1000) <> 0,
                 EStopped := (F AND WORD#16#2000) <> 0, FixtureClear := Parked, ClaimedItem := Claim,
                 NReplies := UINT_TO_INT(INOut), ReplySeq := UINT_TO_INT(IOutSeq), ReplyEpoch := UINT_TO_INT(IOutEpoch),
                 ReplyReason := UINT_TO_INT(IOutReason), ReplyAccepted := IOutAccepted <> 0);
        END_IF;
        OutSeq := U.MsgSeq; OutOp := U.MsgOp;
        IF OutSeq <> 0 THEN OutItem := U.Item; OutRoute := U.Route; OutGross := U.Mass; END_IF;
        CState := U.State; CItem := U.Item; CLane := U.Lane; CRoute := U.Route; CMotion := U.CMotion;
        CTokKind := 2; CTokState := U.State; CTokItem := U.Item; CGrip := U.CGrip;
        CFCode := U.FaultCode; CFState := U.FaultState; CFReason := U.FaultReason;
        IF U.State = 33 THEN
          IF NCompleted < 4 THEN NCompleted := NCompleted + 1; Completed[NCompleted] := U.Item; END_IF;
          NextSequence := U.Seq;
          IF U.Lane = 1 THEN NextLane := 2; ELSE NextLane := 1; END_IF;
          IF NCompleted >= 2 THEN
            Mode := 3;
          ELSE
            L.NextJob(Tick := Tick);
            Mode := 1; ResetNeeded := TRUE;
          END_IF;
        END_IF;
      END_IF;
    END_IF;
    IF Hold THEN
      (* CellControl._hold_command *)
      IF CellFault <> 0 THEN CState := 16;
      ELSIF Mode = 3 THEN CState := 35;
      ELSIF Mode = 2 THEN CState := U.State;
      ELSE CState := L.State; END_IF;
      CItem := L.Item; CLane := L.Lane; CRoute := 0; CMotion := 0; CTokKind := 3; CTokState := 0; CTokItem := 0; CGrip := 1;
      IF CellFault <> 0 THEN CFCode := CellFault; CFState := CellFaultState; CFReason := CellFaultReason;
      ELSIF Mode = 2 THEN CFCode := U.FaultCode; CFState := U.FaultState; CFReason := U.FaultReason;
      ELSE CFCode := L.FaultCode; CFState := L.FaultState; CFReason := 0; END_IF;
    END_IF;
  END_IF;
  IF Latched THEN
    (* safe state: the robot holds its pose and grip (a command with a fault), the fixture holds every axis *)
    CMotion := 0; CTokKind := 3; CTokState := 0; CTokItem := 0; CGrip := 1; CFCode := 7; CFState := 0; CFReason := 0;
    InSeq := 0; OutSeq := 0;
    SafeLatched := 1;
  END_IF;

  (* Output image. *)
  QMode := INT_TO_UINT(Mode); QCmdState := INT_TO_UINT(CState); QCmdItem := INT_TO_UINT(CItem);
  QCmdLane := INT_TO_UINT(CLane); QCmdRoute := INT_TO_UINT(CRoute); QCmdMotion := INT_TO_UINT(CMotion);
  QTokKind := INT_TO_UINT(CTokKind); QTokState := INT_TO_UINT(CTokState); QTokItem := INT_TO_UINT(CTokItem);
  QGrip := INT_TO_UINT(CGrip); QFaultCode := INT_TO_UINT(CFCode); QFaultState := INT_TO_UINT(CFState);
  QFaultReason := INT_TO_UINT(CFReason);
  QProofBits := BOOL_TO_UINT(P.CClamp) + 2 * BOOL_TO_UINT(P.CDock) + 4 * BOOL_TO_UINT(P.CLower)
                + 8 * BOOL_TO_UINT(P.CHooks) + 16 * BOOL_TO_UINT(P.CHoldAll OR Latched) + 32 * BOOL_TO_UINT(P.CCoarseTarget);
  IF Latched THEN QFine := 4; ELSE QFine := INT_TO_UINT(P.CFine); END_IF;
  QProofState := INT_TO_UINT(P.State);
  QInSeq := INT_TO_UINT(InSeq); QInOp := INT_TO_UINT(InOp); QInItem := INT_TO_UINT(InItem);
  QInLane := INT_TO_UINT(InLane); QInJob := INT_TO_UINT(InJob);
  QOutSeq := INT_TO_UINT(OutSeq); QOutOp := INT_TO_UINT(OutOp); QOutItem := INT_TO_UINT(OutItem);
  QOutRoute := INT_TO_UINT(OutRoute);
  QLoadState := INT_TO_UINT(L.State); QLoadItem := INT_TO_UINT(L.Item); QLoadLane := INT_TO_UINT(L.Lane);
  QJobs := INT_TO_UINT(L.Jobs); QLoadSeq := INT_TO_UINT(L.Seq); QQActive := BOOL_TO_UINT(L.QActive);
  QTarget := INT_TO_UINT(L.Target); QNextLane := INT_TO_UINT(NextLane); QResetNeeded := BOOL_TO_UINT(ResetNeeded);
  QNCompleted := INT_TO_UINT(NCompleted);
  QCompleted1 := INT_TO_UINT(Completed[1]); QCompleted2 := INT_TO_UINT(Completed[2]);
  QCompleted3 := INT_TO_UINT(Completed[3]); QCompleted4 := INT_TO_UINT(Completed[4]);
  QNextSequence := INT_TO_UINT(NextSequence);
  IF UnloadExists THEN
    QUnloadState := INT_TO_UINT(U.State); QUnloadItem := INT_TO_UINT(U.Item); QUnloadRoute := INT_TO_UINT(U.Route);
    QUnloadSeq := INT_TO_UINT(U.Seq); QAwaitSeq := INT_TO_UINT(U.AwaitSeq); QAwaitOp := INT_TO_UINT(U.AwaitOp);
    QUnloadOwner := INT_TO_UINT(U.Owner); QUnloadStateSince := U.StateSince; QUnloadStableSince := U.StableSince;
  ELSE
    QUnloadState := 0; QUnloadItem := 0; QUnloadRoute := 0; QUnloadSeq := 0; QAwaitSeq := 0; QAwaitOp := 0;
    QUnloadOwner := 0; QUnloadStateSince := 0; QUnloadStableSince := -1;
  END_IF;
  QProofItem := INT_TO_UINT(P.Item); QProofLid := INT_TO_UINT(P.Lid); QVerdict := INT_TO_UINT(P.Verdict);
  QProofReason := INT_TO_UINT(P.Reason); QHoldSamples := INT_TO_UINT(P.HoldSamples);
  QScrapReserved := BOOL_TO_UINT(P.ScrapReserved); QScrapBefore := INT_TO_UINT(P.ScrapBefore + 1);
  QProofResets := INT_TO_UINT(ProofResets);
  QCellFaultCode := INT_TO_UINT(CellFault); QCellFaultState := INT_TO_UINT(CellFaultState);
  QCellFaultReason := INT_TO_UINT(CellFaultReason); QLoadFaultCode := INT_TO_UINT(L.FaultCode);
  QLoadFaultState := INT_TO_LINT(L.FaultState); QLoadFaultReason := 0;
  QGantryTarget := LREAL_TO_LINT(P.DockTarget * 1099511627776.0);
  QPullTarget := LREAL_TO_LINT(P.CPull * 1099511627776.0);
  QOutGross := LREAL_TO_LINT(OutGross * 1099511627776.0);
  IF L.HasMass THEN QLoadMass := LREAL_TO_LINT(L.Mass * 1099511627776.0); ELSE QLoadMass := 0; END_IF;
  IF P.HasGross THEN QProofGross := LREAL_TO_LINT(P.Gross * 1099511627776.0); ELSE QProofGross := 0; END_IF;
  IF P.HoldSamples > 0 THEN
    QForceMin := LREAL_TO_LINT(P.ForceMin * 1099511627776.0); QForceMax := LREAL_TO_LINT(P.ForceMax * 1099511627776.0);
  ELSE
    QForceMin := 0; QForceMax := 0;
  END_IF;
  QMaxRel := LREAL_TO_LINT(P.MaxRel * 1099511627776.0);
  QQualifiedSince := P.QualifiedSince; QProofSince := P.ProofSince; QLoadStateSince := L.StateSince;
  QProofStateSince := P.StateSince; QLoadSince := L.Since; QProofStableSince := P.StableSince; QScrapSince := P.ScrapSince;
  IF P.HasBase THEN
    QBaseLid := LREAL_TO_LINT(P.BaseLid * 1099511627776.0); QBaseX := LREAL_TO_LINT(P.BaseX * 1099511627776.0);
    QBaseY := LREAL_TO_LINT(P.BaseY * 1099511627776.0); QBaseZ := LREAL_TO_LINT(P.BaseZ * 1099511627776.0);
  ELSE
    QBaseLid := 0; QBaseX := 0; QBaseY := 0; QBaseZ := 0;
  END_IF;
  ClockEcho := SimTick;
  Ack := Req;
END_IF;
END_PROGRAM

CONFIGURATION Config0
  RESOURCE Res0 ON PLC
    TASK MainTask(INTERVAL := T#10ms, PRIORITY := 1);
    PROGRAM Main WITH MainTask : RobotCellControl;
  END_RESOURCE
END_CONFIGURATION
