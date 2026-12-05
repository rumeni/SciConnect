import { describe, expect, it } from "vitest";
import { suggest } from "./choices";
import { matchingInstrumentType, mergeSuggestions, missingReferenceTypes, referenceManufacturers, referenceModels, referenceInstrumentTypes, referenceTypeLabel, referenceTypeName, instrumentModelLabel } from "./instrumentReference";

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

it("keeps stored reference types searchable in both languages including aliases", () => {
  const label = referenceTypeLabel("Real-Time PCR System", "sr");
  expect(label).toContain("Aparat za PCR u realnom vremenu");
  expect(label).toContain("Real-time PCR instrument");
  expect(label).toContain("Real-Time PCR System");
  expect(referenceTypeLabel("Digital PCR instrument", "en")).toContain("Aparat za digitalni PCR");
  expect(referenceTypeLabel("Custom instrument", "sr")).toBe("Custom instrument");
  expect(mergeSuggestions(["Biomerieux"], referenceManufacturers)).toHaveLength(50);
});

it("does not repeat a model's manufacturer prefix", () => {
  expect(instrumentModelLabel("Bio-Rad", "Bio-Rad T100")).toBe("Bio-Rad T100");
  expect(instrumentModelLabel("Bio-Rad", "T100")).toBe("Bio-Rad T100");
});


it("displays a short localized selection without losing bilingual search aliases", () => {
  const name = "Real-Time PCR System";
  const label = referenceTypeLabel(name, "en");
  const option = { id: 42, label, selectedLabel: referenceTypeName(name, "en") };
  expect(option.selectedLabel).toBe("Real-time PCR instrument");
  expect(referenceTypeName(name, "sr")).toBe("Aparat za PCR u realnom vremenu (real-time PCR)");
  expect(suggest([option], "realnom vremenu")).toEqual([option]);
  expect(suggest([option], "Real-Time PCR System")).toEqual([option]);
  expect(referenceTypeName("Custom instrument", "sr")).toBe("Custom instrument");
});


it("recognizes aliases and spelling variants of a stored instrument type before creating a duplicate", () => {
  const stored = [{ id: 42, name: "Real-Time PCR System" }, { id: 43, name: "Custom instrument" }];
  expect(matchingInstrumentType("Aparat za PCR u realnom vremenu (real-time PCR)", stored)?.id).toBe(42);
  expect(matchingInstrumentType(" Real-time PCR instrument ", stored)?.id).toBe(42);
  expect(matchingInstrumentType("custom INSTRUMENT", stored)?.id).toBe(43);
  expect(matchingInstrumentType("Digital PCR instrument", stored)).toBeUndefined();
});
