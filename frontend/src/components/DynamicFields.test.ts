import { describe, expect, it } from "vitest";
import { buildAnswers } from "./DynamicFields";
import type { Field } from "../types";
const field = (type: Field["data_type"], required = true): Field => ({
  id: "eid_field",
  key: "indicator",
  label: "Indicator",
  data_type: type,
  required,
  unit: "",
  display_order: 1,
  help_text: "",
  options: [],
  validation_rules: {},
  measurement_basis: "PERIOD",
});
describe("dynamic reporting answers", () => {
  it("preserves integer zero as a number", () =>
    expect(buildAnswers([field("INTEGER")], { eid_field: "0" })).toEqual([
      { field_id: "eid_field", value: 0 },
    ]));
  it("preserves false as a boolean", () =>
    expect(buildAnswers([field("BOOLEAN")], { eid_field: "false" })).toEqual([
      { field_id: "eid_field", value: false },
    ]));
  it("preserves exact decimal digits and trailing zeroes", () =>
    expect(
      buildAnswers([field("DECIMAL")], { eid_field: "1234567890123456.1234" }),
    ).toEqual([{ field_id: "eid_field", value: "1234567890123456.1234" }]));
  it("rejects excess configured decimal places", () =>
    expect(() =>
      buildAnswers(
        [{ ...field("DECIMAL"), validation_rules: { decimal_places: 2 } }],
        { eid_field: "12.123" },
      ),
    ).toThrow("decimal places"));
  it("rejects fractional or imprecise integer inputs", () => {
    for (const value of ["1.5", "true", "9007199254740993"])
      expect(() =>
        buildAnswers([field("INTEGER")], { eid_field: value }),
      ).toThrow("whole number");
  });
  it("does not turn untouched optional fields into zeros or nulls", () =>
    expect(buildAnswers([field("INTEGER", false)], {})).toEqual([]));
  it("removes an optional answer with null only in update mode", () => {
    expect(
      buildAnswers([field("DATE", false)], { eid_field: "" }, true),
    ).toEqual([{ field_id: "eid_field", value: null }]);
    expect(buildAnswers([field("DATE", false)], { eid_field: "" })).toEqual([]);
  });
  it("retains explicitly reported empty text", () =>
    expect(buildAnswers([field("TEXT", false)], { eid_field: "" })).toEqual([
      { field_id: "eid_field", value: "" },
    ]));
  it("blocks removal of required answers but supports merge updates", () => {
    expect(() =>
      buildAnswers([field("DATE")], { eid_field: "" }, true),
    ).toThrow("required");
    expect(buildAnswers([field("INTEGER")], {}, true)).toEqual([]);
  });
  it("keeps resource-specific encrypted field IDs unchanged", () =>
    expect(
      buildAnswers([field("TEXT")], { eid_field: "A", other_field: "B" }),
    ).toEqual([{ field_id: "eid_field", value: "A" }]));
});
