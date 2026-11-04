within ;
package CPSWetThermalSLMDual
  "Declared dual-line identity of the adopted SLM-2b revision (4 November 2026, re-qualification RQ2). Kept apart from
   CPSWetThermalSLM.mo so that the single-line SLM-2b builds and their F1/F2 evidence stay source-matched."

  model DualFillingLineInputSLT
    "Both filling lines on the shared supplies and utilities with SLM-2b: CPSWetThermalSLM.FillingLineInputSLT with two
     lines. The same each-modifiers make both lines' suction, circulation and equalizer pipes steady with the C-infinity
     transition friction; the shared supply suction and header pipes are the single-line model's. Nothing else changes."
    extends CPSWetThermalSLM.FillingLineInputSLT(nLines=2);
  end DualFillingLineInputSLT;
  annotation(uses(Modelica(version="4.1.0"),Buildings(version="14.0.0")));
end CPSWetThermalSLMDual;
