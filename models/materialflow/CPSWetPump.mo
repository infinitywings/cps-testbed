within ;
package CPSWetPump "Conservative-coordinate realization of the declared MSL pump equations"
  package Medium = CPSWetMaterial.Medium;

  function temperature_du
    "Exact affine-in-T inversion for this declared LinearWater medium, not a generic fluid flash"
    input Real density;
    input Real specificEnergy;
    output Real temperature;
  protected
    Real u0=Medium.specificInternalEnergy(Medium.setState_dTX(density,293.15));
    Real u1=Medium.specificInternalEnergy(Medium.setState_dTX(density,303.15));
  algorithm
    assert(density>0 and u1>u0,"Positive density and positive declared-medium heat capacity required");
    temperature:=293.15+10*(specificEnergy-u0)/(u1-u0);
  end temperature_du;

  model Core
    "Same head/power/finite-volume balances; direct mass/internal-energy/trace coordinates"
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    parameter Real initialFraction=0;
    parameter Real nominalVolumeFlow=.00012;
    parameter Real shutoffHead=3;
    parameter Real initialPressure=100000+9.81*(1/.03-Medium.density(Medium.setState_pTX(100000,298.15))*.005);
    parameter Real volume=.0005;
    parameter Real initialMass=volume*Medium.density(Medium.setState_pTX(initialPressure,298.15));
    Real m(start=initialMass,fixed=true,nominal=.5,stateSelect=StateSelect.always);
    Real U(start=initialMass*Medium.specificInternalEnergy(Medium.setState_pTX(initialPressure,298.15)),
      fixed=true,nominal=50000,stateSelect=StateSelect.always);
    Real mC(start=initialMass*initialFraction,fixed=true,nominal=1e-6,stateSelect=StateSelect.always);
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Thermal.HeatTransfer.Interfaces.HeatPort_a heatPort;
    Modelica.Blocks.Interfaces.RealInput command;
    CPSProcess.Actuator drive(tau=1,rate=.5);
    output Real density=m/volume;
    output Real temperature=temperature_du(density,U/m);
    Medium.ThermodynamicState state=Medium.setState_dTX(density,temperature);
    output Real pressure=Medium.pressure(state);
    output Real enthalpy=Medium.specificEnthalpy(state);
    output Real actualRPM=max(1800*drive.position,1e-3);
    output Real head;
    output Real power=(pressure-inlet.p)*inlet.m_flow/density/.65;
    output Real mass=m,tracerMass=mC,energy=U;
    output Real work(start=0,fixed=true,nominal=1000);
    output Real inverseEnergyResidual=Medium.specificInternalEnergy(state)-U/m;
  equation
    assert(m>0,"Physical pump inventory must remain positive");
    drive.command=command;
    head=(actualRPM/1800)^2*Modelica.Fluid.Machines.BaseClasses.PumpCharacteristics.quadraticFlow(
      inlet.m_flow/density*1800/actualRPM,
      V_flow_nominal={0,nominalVolumeFlow,2*nominalVolumeFlow},head_nominal={shutoffHead,.7*shutoffHead,0});
    pressure-inlet.p=density*9.81*head;
    outlet.p=pressure;
    inlet.h_outflow=enthalpy;outlet.h_outflow=enthalpy;
    inlet.Xi_outflow=Medium.X_default[1:Medium.nXi];outlet.Xi_outflow=Medium.X_default[1:Medium.nXi];
    inlet.C_outflow={mC/m};outlet.C_outflow={mC/m};
    heatPort.T=temperature;
    der(m)=inlet.m_flow+outlet.m_flow;
    der(U)=noEvent(inlet.m_flow*actualStream(inlet.h_outflow)+outlet.m_flow*actualStream(outlet.h_outflow))+power+heatPort.Q_flow;
    der(mC)=noEvent(inlet.m_flow*actualStream(inlet.C_outflow[1])+outlet.m_flow*actualStream(outlet.C_outflow[1]));
    der(work)=power;
  end Core;

  model Pump
    parameter Real initialFraction=0,nominalVolumeFlow=.00012,shutoffHead=3;
    parameter Real initialPressure=100000+9.81*(1/.03-Medium.density(Medium.setState_pTX(100000,298.15))*.005);
    Core core(initialFraction=initialFraction,nominalVolumeFlow=nominalVolumeFlow,
      shutoffHead=shutoffHead,initialPressure=initialPressure);
    inner Modelica.Fluid.System system(p_ambient=100000,T_ambient=298.15,g=9.81,m_flow_small=1e-7);
    Modelica.Fluid.Interfaces.FluidPort_a inlet(redeclare package Medium=Medium);
    Modelica.Fluid.Interfaces.FluidPort_b outlet(redeclare package Medium=Medium);
    Modelica.Thermal.HeatTransfer.Interfaces.HeatPort_a heatPort;
    Modelica.Blocks.Interfaces.RealInput command;
    Modelica.Fluid.Valves.ValveIncompressible dischargeCheck(redeclare package Medium=Medium,
      m_flow_nominal=.12,dp_nominal=200,checkValve=true,allowFlowReversal=false);
    output Real mass=core.mass,tracerMass=core.tracerMass,energy=core.energy,work=core.work;
    output Real actualRPM=core.actualRPM,temperature=core.temperature,pressure=core.pressure;
    output Real inverseEnergyResidual=core.inverseEnergyResidual;
  equation
    connect(inlet,core.inlet);connect(core.outlet,dischargeCheck.port_a);
    connect(dischargeCheck.port_b,outlet);dischargeCheck.opening=1;
    connect(heatPort,core.heatPort);core.command=command;
  end Pump;

  model EOSReference
    parameter Real temperatures[6]={293.15,303.15,313.15,328.15,333.15,338.15};
    parameter Real pressures[4]={97000,100000,108000,150000};
    output Real reconstructedT[6,4],reconstructedP[6,4],reconstructedU[6,4];
    output Real originalU[6,4],density[6,4];
  equation
    for i in 1:6 loop
      for j in 1:4 loop
        density[i,j]=Medium.density(Medium.setState_pTX(pressures[j],temperatures[i]));
        originalU[i,j]=Medium.specificInternalEnergy(Medium.setState_pTX(pressures[j],temperatures[i]));
        reconstructedT[i,j]=temperature_du(density[i,j],originalU[i,j]);
        reconstructedP[i,j]=Medium.pressure(Medium.setState_dTX(density[i,j],reconstructedT[i,j]));
        reconstructedU[i,j]=Medium.specificInternalEnergy(Medium.setState_dTX(density[i,j],reconstructedT[i,j]));
      end for;
    end for;
    annotation(uses(Modelica(version="4.1.0")),experiment(StopTime=.1,Tolerance=1e-9));
  end EOSReference;
end CPSWetPump;
