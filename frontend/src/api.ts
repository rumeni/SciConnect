import type {
  Catalogs,
  CatalogItem,
  AdminInstitution,
  CreatedInstitution,
  DeleteAck,
  EntityDetail,
  EntityKind,
  EntityRef,
  EntitySearchResponse,
  FilterOptions,
  GeocodeResult,
  Institution,
  InstitutionMapPoint,
  InstitutionAnalysis,
  InstitutionInstrument,
  Microorganism,
  Researcher,
  SearchResponse,
} from "./types";
import { getLang, translate, type MessageKey } from "./i18n";
import { adminKey, expire } from "./session";

/** Said in whichever language the tab is showing when the request fails. */
const say = (key: MessageKey, values?: Record<string, string | number>) =>
  translate(getLang(), key, values);

declare global {
  interface Window {
    __SCICONNECT__?: { apiUrl?: string };
  }
}

/**
 * Where the API lives. The runtime value written by the container wins, so a
 * deployed image can be pointed at a different API without being rebuilt; the
 * build-time value serves local development.
 */
const API_URL =
  window.__SCICONNECT__?.apiUrl || import.meta.env.VITE_API_URL || "http://localhost:8000";

/** An error that kept the status, so callers can tell a refusal from a failure. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) {
    const message = await describeFailure(response);
    // A key that worked when this tab signed in has stopped working, most
    // likely because it was changed on the server. Staying "signed in" would
    // only show forms that every write refuses, so the session ends here.
    if (response.status === 401 && adminKey()) expire();
    throw new ApiError(message, response.status);
  }
  return response.json() as Promise<T>;
}

/**
 * The two refusals the server makes on its own say nothing about this form, so
 * they are rewritten into what the person reading the screen has to do next.
 */
async function describeFailure(response: Response): Promise<string> {
  if (response.status === 401) {
    return adminKey() ? say("api.keyExpired") : say("api.keyNeeded");
  }
  if (response.status === 429) {
    const seconds = Number(response.headers.get("Retry-After") ?? 0);
    const wait = seconds > 0 ? ` ${say("api.retry", { seconds })}` : "";
    return `${say("api.tooMany")}${wait}`;
  }
  return readError(response);
}

/** FastAPI reports a plain string for domain errors and a list for validation errors. */
async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (detail === "This institution already offers that analysis type") return say("api.duplicateAnalysis");
    if (detail === "This institution already has that instrument") return say("api.duplicateInstrument");
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (response.status === 422 && item.loc?.at(-1) === "orcid") {
            if (String(item.msg).includes("Invalid ORCID checksum")) return say("api.orcidChecksum");
            return say("api.orcidFormat");
          }
          return `${(item.loc ?? []).slice(1).join(".")}: ${item.msg}`;
        })
        .join("; ");
    }
  } catch {
    /* fall through to the status code */
  }
  return say("api.requestFailed", { status: response.status });
}

function asQuery(filters: Record<string, string>): URLSearchParams {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value) query.append(key, value);
  });
  return query;
}

/**
 * The header that proves this browser may change the catalog.
 *
 * Writes carry it, as do admin catalog and detail reads, which can reveal
 * draft and archived records. Public catalog reads go without it.
 *
 * Sent as `Authorization: Bearer` rather than a custom header: the proxy's
 * access log redacts `Authorization` by default, so the key never lands in it.
 */
function adminHeaders(key: string | null = adminKey()): Record<string, string> {
  return key ? { Authorization: `Bearer ${key}` } : {};
}

function remove<T = unknown>(path: string): Promise<T> {
  return request<T>(path, { method: "DELETE", headers: adminHeaders() });
}

function post<T>(path: string, payload: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...adminHeaders() },
    body: JSON.stringify(payload),
  });
}

function patch<T>(path: string, payload: unknown): Promise<T> {
  return request<T>(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...adminHeaders() },
    body: JSON.stringify(payload),
  });
}

export type LinkAck = { generation: string; institution_analysis_id: number; linked_id: number; detail: string };

const undoQuery = (generation?: string) => generation === undefined ? "" : "?generation=" + encodeURIComponent(generation);

export const api = {
  /**
   * Ask the server whether a key opens the catalog for writing. Sent before the
   * key is stored, so a wrong one never becomes this tab's session.
   */
  checkAdminKey: async (key: string): Promise<{ keyRequired: boolean }> => {
    const response = await fetch(`${API_URL}/api/v1/auth/check`, {
      method: "POST",
      headers: adminHeaders(key.trim()),
    });
    if (response.status === 401) {
      throw new ApiError(say("api.keyWrong"), 401);
    }
    if (!response.ok) {
      throw new ApiError(await describeFailure(response), response.status);
    }
    const body = (await response.json()) as { key_required: boolean };
    return { keyRequired: body.key_required };
  },

  institutions: () => request<Institution[]>("/api/v1/catalog/institutions"),
  adminInstitutions: () =>
    request<AdminInstitution[]>("/api/v1/admin/catalog/institutions", {
      headers: adminHeaders(),
    }),
  instrumentCatalog: () => request<NonNullable<Catalogs["instrumentCatalog"]>>("/api/v1/catalog/instrument-catalog", { headers: adminHeaders() }),
  researcherKeywords: () => request<string[]>("/api/v1/admin/catalog/researcher-keywords", { headers: adminHeaders() }),
  instrumentTypes: () => request<CatalogItem[]>("/api/v1/catalog/instrument-types"),
  analysisTypes: () => request<CatalogItem[]>("/api/v1/catalog/analysis-types"),
  microorganisms: () => request<Microorganism[]>("/api/v1/catalog/microorganisms"),
  researchers: () => request<Researcher[]>("/api/v1/catalog/researchers"),
  institutionInstruments: () =>
    request<InstitutionInstrument[]>("/api/v1/catalog/institution-instruments"),
  institutionAnalyses: () =>
    request<InstitutionAnalysis[]>("/api/v1/catalog/institution-analyses"),

  search: (filters: Record<string, string>, offset = 0) => {
    const query = asQuery(filters);
    if (offset) query.set("offset", String(offset));
    return request<SearchResponse>(`/api/v1/capabilities/search?${query}`);
  },

  filterOptions: (filters: Record<string, string>) =>
    request<FilterOptions>(`/api/v1/capabilities/filter-options?${asQuery(filters)}`),

  createInstitution: (payload: unknown) =>
    post<CreatedInstitution>("/api/v1/catalog/institutions", payload),
  createInstrumentType: (payload: unknown) =>
    post<CatalogItem>("/api/v1/catalog/instrument-types", payload),
  createAnalysisType: (payload: unknown) =>
    post<CatalogItem>("/api/v1/catalog/analysis-types", payload),
  createMicroorganism: (payload: unknown) =>
    post<Microorganism>("/api/v1/catalog/microorganisms", payload),
  createResearcher: (payload: unknown) =>
    post<Researcher>("/api/v1/catalog/researchers", payload),
  createInstitutionInstrument: (payload: unknown) =>
    post<InstitutionInstrument>("/api/v1/catalog/institution-instruments", payload),
  createInstitutionAnalysis: (payload: unknown) =>
    post<InstitutionAnalysis>("/api/v1/catalog/institution-analyses", payload),

  updateInstitution: (id: number, payload: unknown) =>
    patch<CreatedInstitution>(`/api/v1/catalog/institutions/${id}`, payload),
  updateMicroorganism: (id: number, payload: unknown) =>
    patch<Microorganism>(`/api/v1/catalog/microorganisms/${id}`, payload),
  updateResearcher: (id: number, payload: unknown) =>
    patch<Researcher>(`/api/v1/catalog/researchers/${id}`, payload),
  updateInstitutionInstrument: (id: number, payload: unknown) =>
    patch<InstitutionInstrument>(`/api/v1/catalog/institution-instruments/${id}`, payload),
  updateInstitutionAnalysis: (id: number, payload: unknown) =>
    patch<InstitutionAnalysis>(`/api/v1/catalog/institution-analyses/${id}`, payload),

  linkInstrument: (analysisId: number, payload: unknown) =>
    post<LinkAck>(`/api/v1/institution-analyses/${analysisId}/instruments`, payload),
  linkTarget: (analysisId: number, payload: unknown) =>
    post<LinkAck>(`/api/v1/institution-analyses/${analysisId}/targets`, payload),
  linkResearcher: (analysisId: number, payload: unknown) =>
    post<LinkAck>(`/api/v1/institution-analyses/${analysisId}/researchers`, payload),

  unlinkInstrument: (analysisId: number, instrumentId: number, generation?: string) =>
    remove(`/api/v1/institution-analyses/${analysisId}/instruments/${instrumentId}${undoQuery(generation)}`),
  unlinkTarget: (analysisId: number, microorganismId: number, generation?: string) =>
    remove(`/api/v1/institution-analyses/${analysisId}/targets/${microorganismId}${undoQuery(generation)}`),
  unlinkResearcher: (analysisId: number, researcherId: number, generation?: string) =>
    remove(`/api/v1/institution-analyses/${analysisId}/researchers/${researcherId}${undoQuery(generation)}`),

  /** Delete a record. Institutions need `cascade` to take their contents too. */
  removeEntity: (ref: EntityRef, cascade = false) =>
    remove<DeleteAck>(
      `/api/v1${DETAIL_PATHS[ref.kind]}/${ref.id}${cascade ? "?cascade=true" : ""}`,
    ),

  findEntities: (query: string) =>
    request<EntitySearchResponse>(`/api/v1/search?q=${encodeURIComponent(query)}`),

  mapInstitutions: () => request<InstitutionMapPoint[]>("/api/v1/map/institutions"),

  geocode: (query: string) =>
    request<GeocodeResult>(`/api/v1/geocode?q=${encodeURIComponent(query)}`),

  detail: async (ref: EntityRef): Promise<EntityDetail> => {
    const data = await request<never>(`/api/v1${DETAIL_PATHS[ref.kind]}/${ref.id}`, {
      headers: adminHeaders(),
    });
    return { kind: ref.kind, data } as EntityDetail;
  },
};

const DETAIL_PATHS: Record<EntityKind, string> = {
  institution: "/catalog/institutions",
  researcher: "/catalog/researchers",
  instrument: "/catalog/institution-instruments",
  analysis: "/catalog/institution-analyses",
  microorganism: "/catalog/microorganisms",
  "instrument-type": "/catalog/instrument-types",
  "analysis-type": "/catalog/analysis-types",
};

export async function loadCatalogs(includeHidden = false): Promise<Catalogs> {
  const [
    institutions,
    instrumentTypes,
    analysisTypes,
    microorganisms,
    researchers,
    institutionInstruments,
    institutionAnalyses,
    instrumentCatalog,
    researcherKeywords,
  ] = await Promise.all([
    includeHidden ? api.adminInstitutions() : api.institutions(),
    api.instrumentTypes(),
    api.analysisTypes(),
    api.microorganisms(),
    api.researchers(),
    api.institutionInstruments(),
    api.institutionAnalyses(),
    includeHidden ? api.instrumentCatalog() : Promise.resolve([]),
    includeHidden ? api.researcherKeywords() : Promise.resolve([]),
  ]);
  return {
    institutions,
    instrumentTypes,
    analysisTypes,
    microorganisms,
    researchers,
    institutionInstruments,
    institutionAnalyses,
    instrumentCatalog,
    researcherKeywords,
  };
}
