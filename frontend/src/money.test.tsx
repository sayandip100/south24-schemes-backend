import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { rupeesToCrore, storedToCrore, storedToRupees } from "./money";
import { DynamicFields, buildAnswers } from "./components/DynamicFields";
import type { Field } from "./types";

const field: Field = {
  id: "eid_amount",
  key: "estimated_amount",
  label: "Estimated Amount",
  data_type: "DECIMAL",
  unit: "",
  required: true,
  display_order: 1,
  help_text: "",
  options: [],
  validation_rules: {},
  measurement_basis: "PERIOD",
  is_monetary: true,
  rupee_scale: 0,
};
describe("exact rupee-to-crore reporting", () => {
  it.each([
    ["15000000", "1.5"],
    ["10000000", "1"],
    ["1", "0.0000001"],
    ["0.01", "0.000000001"],
    ["0", "0"],
    ["1234567890123456.1234", "123456789.01234561234"],
  ])("converts %s rupees without rounding", (rupees, crore) =>
    expect(rupeesToCrore(rupees)).toBe(crore),
  );
  it("keeps stored rupees intact when saving a previewed amount", () => {
    expect(buildAnswers([field], { eid_amount: "15000000" })).toEqual([
      { field_id: "eid_amount", value: "15000000" },
    ]);
    expect(storedToRupees(field, "15000000.0000")).toBe("15000000");
    expect(storedToCrore(field, "15000000.0000")).toBe("1.5");
  });
  it("edits historical crore/lakh units using rupee input without double conversion", () => {
    for (const scale of [5, 7]) {
      const historic = { ...field, rupee_scale: scale };
      const rupees = storedToRupees(historic, "1.5");
      expect(buildAnswers([historic], { eid_amount: rupees })).toEqual([
        { field_id: "eid_amount", value: "1.5" },
      ]);
    }
  });
  it("renders a rupee input with the live crore equivalent", () => {
    const html = renderToStaticMarkup(
      <DynamicFields
        fields={[field]}
        values={{ eid_amount: "15000000" }}
        onChange={() => {}}
      />,
    );
    expect(html).toContain("Estimated Amount (₹)");
    expect(html).toContain("₹1.5 crore");
    expect(html).toContain('value="15000000"');
  });
  it("leaves nonmonetary decimal inputs unchanged", () => {
    const production = {
      ...field,
      is_monetary: false,
      key: "production",
      label: "Production",
      unit: "MT",
    };
    expect(storedToCrore(production, "15000000")).toBeNull();
    expect(buildAnswers([production], { eid_amount: "12.5" })[0].value).toBe(
      "12.5",
    );
  });
  it("distinguishes empty/invalid input from a reported zero", () => {
    for (const value of [null, undefined, "", "not money", "Infinity", "1e7"])
      expect(rupeesToCrore(value)).toBeNull();
    expect(rupeesToCrore("0")).toBe("0");
  });
});
