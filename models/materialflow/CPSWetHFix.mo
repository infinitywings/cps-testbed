within ;
package CPSWetHFix
  "Plan H-fix (declared 30 Nov 2026, docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md): the adopted SLM-2b filling
   lines with the mix-low cut on the combined mix level with hysteresis, an isolating recirculation valve, and
   (revision v3) an inlet-high switch with hysteresis.
   Nothing else changes."
  model FillingLineInputSLT
    "SLM-2b single filling line with both H-fixes"
    extends CPSWetThermalSLM.FillingLineInputSLT(line(each mixLowHysteresis=true,each isolatingRecirculation=true,each inletHighHysteresis=true));
  end FillingLineInputSLT;

  model DualFillingLineInputSLT
    "SLM-2b dual filling lines on the shared supplies and utilities with both H-fixes"
    extends FillingLineInputSLT(nLines=2);
  end DualFillingLineInputSLT;
  annotation(uses(Modelica(version="4.1.0"),Buildings(version="14.0.0")));
end CPSWetHFix;
