within ;
package CPSWetSmoothFriction
  "Infinitely smooth wall friction for steady-state (algebraic-flow) local pipes (declared after SLM-STALL, 3 November 2026).

   With steady-state momentum a pipe's flow is an explicit function m = f(dp) of very stiff pressure states. The MSL
   characteristics are only C1 (WallFriction.Detailed interpolates between Re 2000 and 4000; LaminarAndQuadraticTurbulent
   joins at Re_turbulent with regRoot2; the static head switches between rho_a and rho_b near zero flow), and DDASKR's
   corrector chattered across the Re = 4000 joint of the line suction pipe (outputs/wet_native_slmstall_20261103).
   Here dp_friction = a*m + b*m*|m| (exact Hagen-Poiseuille laminar term plus a quadratic turbulent term with a fixed
   Blasius friction factor at Re = 1e4) is inverted in closed form, |dp| is smoothed by dpSmooth, and the static head uses
   the mean density of both ports. Mass, trace and energy balances of the pipe are untouched; only the momentum law differs."
  constant Real lambdaTurbulent=0.316/1e4^0.25 "Blasius friction factor at Re = 1e4 (0.0316)";
  constant Real dpSmooth(unit="Pa")=1e-3 "Smoothing of |dp|; changes the zero-flow conductance by a negligible fraction";

  package Friction "Laminar + quadratic turbulent superposition, C-infinity in dp"
    extends Modelica.Fluid.Pipes.BaseClasses.WallFriction.PartialWallFriction(
      final use_mu=true,final use_roughness=false,final use_dp_small=false,final use_m_flow_small=false,
      final use_Re_turbulent=false);

    redeclare function extends massFlowRate_dp
      "m_flow = 2*dp/(a + sqrt(a^2 + 4*b*|dp|)), the exact inverse of dp = a*m + b*m*|m| with smoothed |dp|"
    protected
      Real a "Laminar coefficient (dp = a*m)";
      Real b "Turbulent coefficient (dp = b*m*|m|)";
    algorithm
      a:=128*length*(mu_a+mu_b)/(Modelica.Constants.pi*diameter^4*(rho_a+rho_b));
      b:=16*CPSWetSmoothFriction.lambdaTurbulent*length/(Modelica.Constants.pi^2*diameter^5*(rho_a+rho_b));
      m_flow:=2*dp/(a+sqrt(a^2+4*b*sqrt(dp^2+CPSWetSmoothFriction.dpSmooth^2)));
      annotation(smoothOrder=100);
    end massFlowRate_dp;

    redeclare function extends pressureLoss_m_flow
      "dp = a*m + b*m*|m| (used only by pipes that keep their momentum dynamics)"
    protected
      Real a;
      Real b;
    algorithm
      a:=128*length*(mu_a+mu_b)/(Modelica.Constants.pi*diameter^4*(rho_a+rho_b));
      b:=16*CPSWetSmoothFriction.lambdaTurbulent*length/(Modelica.Constants.pi^2*diameter^5*(rho_a+rho_b));
      dp:=a*m_flow+b*m_flow*noEvent(abs(m_flow));
    end pressureLoss_m_flow;

    redeclare function extends massFlowRate_dp_staticHead
      "Static head with the mean port density, so there is no flow-direction switch near zero flow"
    algorithm
      m_flow:=massFlowRate_dp(dp-g_times_height_ab*(rho_a+rho_b)/2,rho_a,rho_b,mu_a,mu_b,length,diameter,crossArea);
      annotation(smoothOrder=100);
    end massFlowRate_dp_staticHead;

    redeclare function extends pressureLoss_m_flow_staticHead
    algorithm
      dp:=pressureLoss_m_flow(m_flow,rho_a,rho_b,mu_a,mu_b,length,diameter,crossArea)+g_times_height_ab*(rho_a+rho_b)/2;
    end pressureLoss_m_flow_staticHead;
  end Friction;

  model PipeFlow
    "DetailedPipeFlow's settings with the smooth wall friction above"
    extends Modelica.Fluid.Pipes.BaseClasses.FlowModels.PartialGenericPipeFlow(
      redeclare package WallFriction=CPSWetSmoothFriction.Friction,
      pathLengths_internal=pathLengths,
      dp_nominal(start=1,fixed=false),
      m_flow_nominal=if system.use_eps_Re then system.m_flow_nominal else 1e2*m_flow_small,
      Res_turbulent_internal=Re_turbulent*ones(n-1));
  initial equation
    if system.use_eps_Re then
      dp_nominal=dp_fric_nominal+g*sum(dheights)*rho_nominal;
    else
      dp_nominal=1e3*dp_small;
    end if;
  end PipeFlow;
  package Transition
    "SLM-2b: MSL WallFriction.Detailed laminar (Re = lambda2/64) and turbulent (explicit Colebrook in lambda2) branches,
     unchanged outside Detailed's own transition Re1..Re_turbulent, joined inside it by a geometric blend log Re =
     (1-w) log Re_lam + w log Re_turb with the compact C-infinity step w = f(t)/(f(t)+f(1-t)), f(t) = exp(-1/t), t linear
     in log lambda2 between lambda2(Re1) and lambda2(Re_turbulent). Monotone for D = 6..30 mm (offline check). Mean port
     density and viscosity replace Detailed's flow-direction switch; the static head uses the mean density."
    extends Modelica.Fluid.Pipes.BaseClasses.WallFriction.PartialWallFriction(
      final use_mu=true,final use_roughness=true,final use_dp_small=false,final use_m_flow_small=false,
      final use_Re_turbulent=true);

    redeclare function extends massFlowRate_dp
    protected
      Real Delta=roughness/diameter "Relative roughness";
      Real Re1=min((745*Modelica.Math.exp(if Delta<=0.0065 then 1 else 0.0065/Delta))^0.97,Re_turbulent)
        "Re leaving the laminar curve (as Detailed)";
      Real lambda2_1=64*Re1;
      Real lambda2_2=0.25*(Re_turbulent/Modelica.Math.log10(Delta/3.7+5.74/Re_turbulent^0.9))^2
        "lambda2 entering the turbulent curve (as Detailed)";
      Real mu=(mu_a+mu_b)/2;
      Real rho=(rho_a+rho_b)/2;
      Real lambda2;
      Real Re;
      Real Re_turb;
      Real t;
      Real fa;
      Real fb;
      Real w;
    algorithm
      lambda2:=noEvent(abs(dp))*2*diameter^3*rho/(length*mu*mu);
      if noEvent(lambda2<=lambda2_1) then
        Re:=lambda2/64;
      else
        Re_turb:=-2*sqrt(lambda2)*Modelica.Math.log10(2.51/sqrt(lambda2)+0.27*Delta);
        if noEvent(lambda2>=lambda2_2) then
          Re:=Re_turb;
        else
          t:=Modelica.Math.log(lambda2/lambda2_1)/Modelica.Math.log(lambda2_2/lambda2_1);
          fa:=Modelica.Math.exp(-1/t);fb:=Modelica.Math.exp(-1/(1-t));w:=fa/(fa+fb);
          Re:=Modelica.Math.exp((1-w)*Modelica.Math.log(lambda2/64)+w*Modelica.Math.log(Re_turb));
        end if;
      end if;
      m_flow:=crossArea/diameter*mu*(if noEvent(dp>=0) then Re else -Re);
      annotation(smoothOrder=100);
    end massFlowRate_dp;

    redeclare function extends pressureLoss_m_flow
      "Detailed's inverse (used only by pipes that keep their momentum dynamics)"
    algorithm
      dp:=Modelica.Fluid.Pipes.BaseClasses.WallFriction.Detailed.pressureLoss_m_flow(m_flow,rho_a,rho_b,mu_a,mu_b,
        length,diameter,crossArea,roughness,m_flow_small,Re_turbulent);
    end pressureLoss_m_flow;

    redeclare function extends massFlowRate_dp_staticHead
    algorithm
      m_flow:=massFlowRate_dp(dp-g_times_height_ab*(rho_a+rho_b)/2,rho_a,rho_b,mu_a,mu_b,length,diameter,crossArea,
        roughness,dp_small,Re_turbulent);
      annotation(smoothOrder=100);
    end massFlowRate_dp_staticHead;

    redeclare function extends pressureLoss_m_flow_staticHead
    algorithm
      dp:=pressureLoss_m_flow(m_flow,rho_a,rho_b,mu_a,mu_b,length,diameter,crossArea,roughness,m_flow_small,Re_turbulent)
        +g_times_height_ab*(rho_a+rho_b)/2;
    end pressureLoss_m_flow_staticHead;
  end Transition;

  model PipeFlowT
    "DetailedPipeFlow's settings with the Transition wall friction above"
    extends Modelica.Fluid.Pipes.BaseClasses.FlowModels.PartialGenericPipeFlow(
      redeclare package WallFriction=CPSWetSmoothFriction.Transition,
      pathLengths_internal=pathLengths,
      dp_nominal(start=1,fixed=false),
      m_flow_nominal=if system.use_eps_Re then system.m_flow_nominal else 1e2*m_flow_small,
      Res_turbulent_internal=Re_turbulent*ones(n-1));
  initial equation
    if system.use_eps_Re then
      dp_nominal=dp_fric_nominal+g*sum(dheights)*rho_nominal;
    else
      dp_nominal=1e3*dp_small;
    end if;
  end PipeFlowT;
  annotation(uses(Modelica(version="4.1.0")));
end CPSWetSmoothFriction;
