import { describe, expect, it } from "vitest";
import { mergeSuggestions, missingReferenceTypes, referenceManufacturers, referenceModels, referenceInstrumentTypes } from "./instrumentReference";

describe("curated instrument references", () => {
  it("contains the complete catalog independent of stored inventory", () => {
    expect(referenceManufacturers).toHaveLength(50);
    expect(referenceModels).toHaveLength(90);
    expect(referenceInstrumentTypes).toHaveLength(30);
    expect(new Set(referenceManufacturers).size).toBe(50);
    expect(new Set(referenceModels).size).toBe(90);
    expect(referenceInstrumentTypes.every(item => item.name && item.sr)).toBe(true);
    expect(missingReferenceTypes([])).toHaveLength(30);
  });

  it("merges reference and user-created suggestions without duplicates", () => {
    expect(mergeSuggestions(["  bioMérieux ", "Custom maker", ""], referenceManufacturers))
      .toHaveLength(51);
    expect(mergeSuggestions(["Custom model"], referenceModels)).toContain("Custom model");
    expect(mergeSuggestions([], referenceModels)).toContain("Haier Biomedical DW-86L728J");
  });

  it("recognizes existing English, Serbian and legacy type labels", () => {
    const existing = [{name: "Real-Time PCR System"}, {name: "  FLOW CYTOMETER "}, {name: "Autoklav"}];
    const names = missingReferenceTypes(existing).map(item => item.name);
    expect(names).not.toContain("Real-time PCR instrument");
    expect(names).not.toContain("Flow cytometer");
    expect(names).not.toContain("Autoclave");
    expect(names).toHaveLength(27);
  });
});
