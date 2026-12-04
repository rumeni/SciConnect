import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { orcidHref } from "./orcid";

describe("ORCID profile links", () => {
  it("links a canonical or www URL including a lowercase X", () => {
    expect(orcidHref("http://www.orcid.org/0000-0002-1694-233x/"))
      .toBe("https://orcid.org/0000-0002-1694-233X");
  });
  it("never links malformed, invalid checksum or legacy demo identities", () => {
    expect(orcidHref("0000-0002-1825-0098")).toBeUndefined();
    expect(orcidHref("https://example.org/0000-0002-1825-0097")).toBeUndefined();
    expect(orcidHref("0000-0002-0018-0000", "demo@example.org")).toBeUndefined();
    expect(orcidHref(null)).toBeUndefined();
  });
});

describe("ORCID API error localization", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubGlobal("window", { __SCICONNECT__: { apiUrl: "http://api.example.test" } });
  });
  afterEach(() => vi.unstubAllGlobals());
  it.each([
    ["sr", "Invalid ORCID checksum", "Kontrolna cifra ORCID identifikatora nije ispravna."],
    ["en", "Invalid ORCID checksum", "The ORCID check digit is incorrect."],
    ["sr", "ORCID must be a valid identifier or ORCID URL",
      "Unesite ispravan ORCID identifikator ili adresu ORCID profila."],
    ["en", "ORCID must be a valid identifier or ORCID URL",
      "Enter a valid ORCID identifier or ORCID profile URL."],
  ] as const)("localizes %s: %s", async (lang, msg, expected) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
      detail: [{ loc: ["body", "orcid"], msg: "Value error, " + msg }],
    }), { status: 422 })));
    const { setLang } = await import("./i18n");
    const { api } = await import("./api");
    setLang(lang);
    await expect(api.createResearcher({ orcid: "invalid" })).rejects.toThrow(expected);
  });
});
