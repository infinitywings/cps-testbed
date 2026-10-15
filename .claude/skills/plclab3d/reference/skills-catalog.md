# PLC-Lab 3D Studio skill tags

Sources: MHJ Blender add-on v3.17 (`plc_lab_3d_studio_blender_plugin_v3_17.py`), MHJ wiki
(https://www.mhj-wiki.de/en/plc-lab-3d-studio/skill-sensors/, skill-actuators/, skill-other/),
and the `CadObjectsSettings.json` of the 20 example projects in
`~/OneDrive/Documents/PLC-Lab-3D-Studio`. Lines marked *(observed)* were verified in the
conveyor_demo end-to-end test on 2026-10-14; everything else is from docs/examples.

## How a tag works

- A skill is a `{Tag}` anywhere in the **Blender object name**. Tags are case-insensitive
  and can be combined: `Belt {Conveyor}{-X}{Collider} M1`.
- A **plain word** in the name (no braces) is the default symbol, e.g. `M1`, `B1`, `P1`.
  *(observed)* Sensors and lamps bind it automatically (Lamp `Address`, LightBarrier
  `BoolValue`, SwitchOrButton). Actuator inputs do **not**: Conveyor `MoveForward`
  defaults to `"1"` (always on) and Creator `CreateNextItem` to `"0"`, so bind those in
  the Skill Manager or in `CadObjectsSettings.json`.
- Symbol fields hold a symbol name from `station0.symbols.csv`, or the constants
  `"0"` / `"1"`. PLC-Lab stores them as `"M1 ;comment"` once resolved.
- In the Skill Manager, an orange bar marks a field driven by a PLC **output** (Q), a
  teal bar a field that feeds a PLC **input** (I).
- Settings are keyed by the exact object name. Renaming an object in Blender orphans its
  settings (see project-files.md, `cad_settings.py adopt`).

## Axes (important)

- Axis tags: `{X} {Y} {Z} {-X} {-Y} {-Z}` (also `{xn} {yn} {zn}` in older models). They are
  the object's **local** axes.
- `Axis` enum in JSON: X=0, Y=1, Z=2, Xn=3, (Yn=4, Zn=5 presumed).
- *(observed)* **X is mirrored between Blender and PLC-Lab** (Unity is left-handed): a
  conveyor tagged `{X}` transports towards Blender **−X**. To move towards Blender +X use
  `{-X}` and Axis=3. A light barrier tagged `{Y}` shoots towards Blender +Y (not mirrored).
  Z is unverified — check a new axis once with a quick run.

## Sensors

| Tag | JSON class | Key fields | Notes |
|---|---|---|---|
| `{LightBarrier}` | LightBarrierProperties | Axis, BoolValue, IsNc, ValueAnalog, Min/MaxAnalogValue, InvertAnalog | Object turns into a red beam. **Origin = light exit**, beam runs along Axis for the object's length. *(observed)* any collider in the beam (rails!) interrupts it; IsNc defaults to true → free beam = TRUE, interrupted = FALSE. |
| `{LimitSwitch}` | LimitSwitchProperties | Value, IsNC, SensorTriggerType, ColorChangeIfTriggered | Modifiers `{inductive}` `{capacitive}` `{optical}`; often combined with `{Hide}`. |
| `{SwitchOrButton}` | SwitchOrButtonProperties | Address, IsNC, IsSwitch, IsRotateSwitch, Axis, MovementOnPressed, HotkeyAZ, ClickOnStart, Color, SecondContact | Modifiers `{NC}` `{emergency}` `{main}` `{rotate}` `{switch}`. Clicked by the user in the 3D view. |
| `{Potentiometer}` | PotentiometerProperties | Axis, MinValue, MaxValue, CurrentValue, AngleRange, StepSize, BoolMapping | Also used as multi-position switch. |
| `{SlidingPot}` | MySliderProperties | Axis, Min, Max, Value, MovementRange, Steps | |
| `{UltrasonicSensor}` | UltrasonicProperties | CurrentDistance, CurrentIsTouching, RangeMin, RangeMax, Invert | |
| `{WeightSensor}` | – | – | Not used in the examples. |

## Actuators

| Tag | JSON class | Key fields | Notes |
|---|---|---|---|
| `{Conveyor}` | ConveyerBeltProperties | Axis, MoveForward, MoveBackwards, MoveForwardFast, MoveBackwardsFast, SpeedDefault, SpeedAnalog, SpeedAnalogFactor, Increments, ResetIncrements, TextureSpeed, RadialConveyor | Needs `{Collider}` too. Material named **`Universal-Belt`** gets PLC-Lab's animated belt texture *(observed)*. SpeedDefault 4.0 ≈ 0.04 m/s *(observed: 0.9 m in ~22 s)*. Increments = INT16 encoder, 1 inc = 1 mm. |
| `{Drive-2-Point}` | Drive2PointProperties | Axis, ToMin, ToMax, ToInitial, IsAtMin, IsAtMax, IsAtInitial, StrokeLength, DurationInSeconds, InitialPosition, SpringReturnBehavior, ImpulseBehavior, LinkedObjects | Pneumatic cylinder. Moves along local axis; children move with it. |
| `{Drive-2-Point-Rotation}` | Drive2PointRotationProperties | Axis, ToMin, ToMax, MaxDegree, DegreeInitial, Speed, IsAtMin, IsAtMax | Swivel. |
| `{Drive-2-Point-Physic}` | – | – | Physics-based variant. |
| `{ServoDrive}` / `{ServoDrive-Rotation}` | DrivePositionProperties | Axis, TargetPosition, StartMoving, IsMoving, Ready, CurrentPosition, DistanceInMM, DurationInSeconds, RangeMin, RangeMax, IsAtMin, IsAtMax | Positioning axis (INT/FLOAT target). |
| `{EndlessRotation}` | EndlessRotationProperties | Axis, Clockwise, CounterClockwise, RotationSpeedRPM, CurrentAngle | Motors, drills. |
| `{Lamp}` | LampProperties | Address, Color | Colour modifiers `{WHITE}{GREEN}{RED}{GRAY}{BLUE}{YELLOW}`. *(observed)* auto-binds the plain word. |
| `{Magnet}` | MagnetProperties | OnOff, Off, NegateMagnet, DelayInSeconds, PickWhenNotMoving, UseFixedJoint | Gripper. |
| `{Joint}` | PhysicJointProperties | Axis, JointType, LimitMin, LimitMax, UseLimits, UseSpring | Physical hinge. |
| `{LiquidContainer}` | LiquidContainerProperties | FillLevelMax/Min, CurrentFillLevel(Percent), SupplySlots, DrainSlots, Sensors | Tanks. |
| `{RobotKinematicsV2}` | RobotKinematicsProperties | Joints, DhSettings, Movement, ProgramNr, Start, Stop, Ready, IsMoving | Each joint one local axis tag; TCP child of last joint `{tcp}{z-}`; targets `{RobotPos1}…` as direct children of the base. Use the add-on's Robot panel. |
| `{RotateOnMovement}` | RotateOnMovementProperties | Axis, ReferenceObjectName, Speed, Invert | Rollers following a drive. |
| `{SimpleCar}` / `{Car}` | CarSkillProperties | GasPedal, Steering, MaxDriveSpeed, … | |
| others | – | – | `{DriveLink}` `{DriveUniversal}` `{ExactPosition}` `{Deform}` `{KeepInitRotation}` `{ScaleSize}` `{LinkUnlinkPlayer}` `{Pusher}` `{Pushable}` |

## Other

| Tag | JSON class | Key fields | Notes |
|---|---|---|---|
| `{Collider}` | Assets.Scripts.Tags.ColliderClassProperties | Enable, ColliderType, EnableCollision, EnableSensorTriggering, PhysicLayer, MaterialProperties (friction) | Static geometry parts touch. `{mesh}` = mesh collider (default is box). `{COL}` appears in old models. |
| `{Player}` | PlayerProperties | Mass, UseGravity, Drag, IsMagnetic, AllowMouseDrag, RemoveOnMouseClick, PlayerConstraints | Movable workpiece; usually child of a Creator as template, with `{Collider}`. |
| `{Creator}` | CreatorMultiProperties | Disable, CreateNextItem, CreateRandomItem, CreateAlways, DelayInSeconds, PauseInSecondsAfterCreate, MaxNumberOfChilds, AutoDestroy | Children with `{Player}` are the templates. *(observed)* Copies spawn at the **Creator's origin**, not at the template; the template itself stays where it is in RUN as a static, visible collider, so park it away from the spawn point and the part path (MHJ examples keep templates on a side table). A template directly below the Creator made parts pile up on it and get flung off the belt. CreateNextItem is level-triggered: it keeps spawning while TRUE, so set PauseInSecondsAfterCreate (e.g. 1.0) longer than your pulse. *(measured 2026-10-15, docs/STACKING_CALIBRATION.md)* With a 1.0 s pause, K1 held TRUE makes one part per second, and so does a 5 Hz K1 toggle: the pause, not the edges, sets the rate. A part spawned into a part still sitting at the origin (belt stopped) is ejected hard by PhysX, up into the air or over the rails. |
| `{Destroyer}` | DestroyerProperties | IsEnabled, DestroyOnlyCreatorId | Removes Player objects that touch it. |
| `{Hide}` | HideObjectProperties | HideAddress, Negate, IsRecursiv | Hidden in the simulation (e.g. sensor helpers). |
| `{3D-Label}` | Label3DProperties | Content, FontSize, ColorString, RotateToCamera, LabelType | Usually on an Empty. |
| `{Tools}` | Assets.Scripts.Helper.PlayerToolsProperties | CalculatorsBool, CalculatorsAnalog | Internal logic helpers. |
| `{MoveableLight}` `{SceneLight}` `{PlayAudio}` `{Particle}` `{ObjectHelper}` `{SprayHead}` `{ColorSwitcher}` | – | – | Effects. |
| `{do_not_render_in_studio}` | – | – | Helper/grouping objects; add-on can dissolve their collections. |
| `{sm-hide}` `{sm-fav}` | – | – | Skill Manager display hints. |
