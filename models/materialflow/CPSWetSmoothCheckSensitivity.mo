within ;
package CPSWetSmoothCheckSensitivity
  "One-at-a-time leakage and closing-pressure variants of the opt-in smooth-check candidate; CPSWetSmoothCheck unchanged"
  // Package-constant modifiers (v1 of this file) flatten but fail OpenModelica 1.27.1 SimCode
  // (createModelInfo); the variants therefore modify the ten check components directly.

  model FeedLineInputBase
    "CPSWetSmoothCheck.FeedLineInput with leakage and closing pressure set at all ten check sites"
    parameter Real checkLeakage=CPSWetSmoothCheck.leakage "Kv(closed)/Kv(open)";
    parameter Real checkClosing(unit="Pa")=CPSWetSmoothCheck.closingFraction*200 "dpValve_closing";
    extends CPSWetSmoothCheck.FeedLineInput(
      water(pump(dischargeCheck(l=checkLeakage,dpValve_closing=checkClosing)),
        bypass(check(l=checkLeakage,dpValve_closing=checkClosing))),
      stock(pump(dischargeCheck(l=checkLeakage,dpValve_closing=checkClosing)),
        bypass(check(l=checkLeakage,dpValve_closing=checkClosing))),
      line(each recirculation(dischargeCheck(l=checkLeakage,dpValve_closing=checkClosing)),
        each waterFeed(check(l=checkLeakage,dpValve_closing=checkClosing)),
        each stockFeed(check(l=checkLeakage,dpValve_closing=checkClosing)),
        each toReactor(check(l=checkLeakage,dpValve_closing=checkClosing)),
        each toBuffer(check(l=checkLeakage,dpValve_closing=checkClosing)),
        each toReceiver(check(l=checkLeakage,dpValve_closing=checkClosing))));
  end FeedLineInputBase;

  package LeakLow "l one decade below the Buildings default"
    model FeedLineInput extends FeedLineInputBase(checkLeakage=1e-4); end FeedLineInput;
    model FeedLineReference extends CPSNativeLine.FeedLineReference(redeclare model PlantModel=FeedLineInput); end FeedLineReference;
  end LeakLow;

  package LeakHigh "l one decade above the Buildings default"
    model FeedLineInput extends FeedLineInputBase(checkLeakage=1e-2); end FeedLineInput;
    model FeedLineReference extends CPSNativeLine.FeedLineReference(redeclare model PlantModel=FeedLineInput); end FeedLineReference;
  end LeakHigh;

  package CloseLow "dpValve_closing 50 Pa instead of 100 Pa"
    model FeedLineInput extends FeedLineInputBase(checkClosing=50); end FeedLineInput;
    model FeedLineReference extends CPSNativeLine.FeedLineReference(redeclare model PlantModel=FeedLineInput); end FeedLineReference;
  end CloseLow;

  package CloseHigh "dpValve_closing 150 Pa instead of 100 Pa"
    model FeedLineInput extends FeedLineInputBase(checkClosing=150); end FeedLineInput;
    model FeedLineReference extends CPSNativeLine.FeedLineReference(redeclare model PlantModel=FeedLineInput); end FeedLineReference;
  end CloseHigh;
end CPSWetSmoothCheckSensitivity;
