within ;
package CPSWetThermalSLM
  "Further declared steady-local momentum candidates after SLM-STALL (3 November 2026). Kept apart from CPSWetThermal.mo so
   that the adopted SLM-1 build and its F1/F2 evidence stay source-matched."

  model FillingLineInputSLC
    "Candidate SLM-1c: SLM-1 except that the line circulation pipe (recirculation pump discharge check -> mix2) keeps its
     inertance. Its flow is then a state again, so the check-valve and pipe-friction regularizations near zero flow act on
     der(m_flow) instead of directly on the stiff pump-volume pressure. Equalizer, suction and supply pipes stay steady."
    extends CPSWetThermal.FillingLineInput(
      water(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
      stock(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
      line(each suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))),
        each equalizer(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState))));
  end FillingLineInputSLC;

  model FillingLineInputSLD
    "Candidate SLM-1d: SLM-1c with mass/internal-energy (extensive) integration coordinates in mix1 and mix2 instead of
     level/temperature. Same equations and parameters, only state selection differs, so a lightly damped tank-circulation
     mode that DASSL steps over can no longer turn into a mixing-tank mass drift (SLM-1b and SLM-1c failed conservation that way)."
    extends FillingLineInputSLC(line(each mix1(useExtensiveStates=true),each mix2(useExtensiveStates=true)));
  end FillingLineInputSLD;

  model FillingLineInputSLS
    "Candidate SLM-2: SLM-1 (the same steady-state pipes) with the infinitely smooth CPSWetSmoothFriction.PipeFlow momentum
     law in exactly those pipes. All storage, valves, pumps and the I/O contract are SLM-1's."
    extends CPSWetThermal.FillingLineInput(
      water(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,
          redeclare model FlowModel=CPSWetSmoothFriction.PipeFlow))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlow))),
      stock(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,
          redeclare model FlowModel=CPSWetSmoothFriction.PipeFlow))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlow))),
      line(each suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,
          redeclare model FlowModel=CPSWetSmoothFriction.PipeFlow))),
        each circulation(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlow)),
        each equalizer(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlow))));
  end FillingLineInputSLS;

  model FillingLineInputSLT
    "Candidate SLM-2b: SLM-1 (the same steady-state pipes) with CPSWetSmoothFriction.PipeFlowT, i.e. MSL Detailed friction
     outside its transition and a C-infinity transition, in exactly those pipes. Everything else is SLM-1."
    extends CPSWetThermal.FillingLineInput(
      water(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,
          redeclare model FlowModel=CPSWetSmoothFriction.PipeFlowT))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlowT))),
      stock(suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,
          redeclare model FlowModel=CPSWetSmoothFriction.PipeFlowT))),
        header(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlowT))),
      line(each suction(stored(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,
          redeclare model FlowModel=CPSWetSmoothFriction.PipeFlowT))),
        each circulation(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlowT)),
        each equalizer(pipe(momentumDynamics=Modelica.Fluid.Types.Dynamics.SteadyState,redeclare model FlowModel=CPSWetSmoothFriction.PipeFlowT))));
  end FillingLineInputSLT;
  annotation(uses(Modelica(version="4.1.0"),Buildings(version="14.0.0")));
end CPSWetThermalSLM;
