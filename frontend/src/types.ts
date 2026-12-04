export type CatalogItem = {
  id: number;
  name: string;
};

export type Institution = {
  id: number;
  name: string;
  slug: string;
  city: string;
  country: string;
  /** Included for admin selector records; public search summaries omit it. */
  status?: "draft" | "active" | "archived";
};

export type AdminInstitution = Institution & {
  status: "draft" | "active" | "archived";
};

/** What the create endpoint answers: the summary plus the derived position. */
export type CreatedInstitution = Institution & {
  description: string | null;
  address: string | null;
  website: string | null;
  contact_email: string | null;
  status: string;
  latitude: number | null;
  longitude: number | null;
  location_manual?: boolean;
  /** Only in the answer to an edit: the address changed, but the pin could not move. */
  location_stale?: boolean;
};

export type Microorganism = {
  id: number;
  scientific_name: string;
  common_name: string | null;
  description?: string | null;
};

export type Researcher = {
  id: number;
  institution_id: number;
  full_name: string;
  title: string | null;
  email: string | null;
  orcid: string | null;
  expertise: string | null;
  keywords?: string[];
  status: string;
};

export type InstitutionInstrument = {
  id: number;
  institution_id: number;
  instrument_type_id: number;
  display_name: string | null;
  manufacturer: string | null;
  model: string | null;
  status: string;
};

export type InstitutionAnalysis = {
  id: number;
  institution_id: number;
  analysis_type_id: number;
  public_name: string | null;
  description: string | null;
  turnaround_days: number | null;
  availability: string;
};

export type InstrumentMatch = {
  id: number;
  instrument_type_id: number;
  type_name: string;
  display_name: string | null;
  manufacturer: string | null;
  model: string | null;
  status: string;
};

export type ResearcherMatch = {
  id: number;
  full_name: string;
  title: string | null;
  email: string | null;
  orcid: string | null;
  expertise: string | null;
  keywords?: string[];
  status: string;
  role: string | null;
};

export type AnalysisMatch = {
  id: number;
  analysis_type_id: number;
  type_name: string;
  public_name: string | null;
  availability: string;
  turnaround_days: number | null;
  instruments: InstrumentMatch[];
  targets: { id: number; scientific_name: string }[];
  researchers: ResearcherMatch[];
};

export type CapabilityResult = {
  institution: Institution;
  matched_instruments: InstrumentMatch[];
  matched_analyses: AnalysisMatch[];
  matched_researchers: ResearcherMatch[];
};

export type SearchResponse = {
  items: CapabilityResult[];
  total: number;
  limit: number;
  offset: number;
  /** Every matching institution, beyond this page; used to mark them on the map. */
  institution_ids: number[];
};

/** What a removal actually removed. */
export type DeleteAck = {
  kind: string;
  id: number;
  label: string;
  detail: string;
  also_removed: Record<string, number>;
};

/** A record whose name contains what was typed into the search bar. */
export type EntityMatch = {
  kind: EntityKind;
  id: number;
  label: string;
  note: string | null;
};

export type EntitySearchResponse = {
  query: string;
  items: EntityMatch[];
  truncated: boolean;
};

export type InstitutionMapPoint = {
  id: number;
  name: string;
  address: string | null;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
};

export type GeocodeResult = {
  latitude: number;
  longitude: number;
  label: string;
};

/** Where the visitor said they are, and how they told us. */
export type ViewerLocation = {
  latitude: number;
  longitude: number;
  label: string;
  source: "device" | "address";
};

export type FilterOption = {
  id: number;
  label: string;
};

/** The values each filter can still offer, given the other current choices. */
export type FilterOptions = {
  institutions: FilterOption[];
  instrument_types: FilterOption[];
  analysis_types: FilterOption[];
  microorganisms: FilterOption[];
  researchers: FilterOption[];
  cities: string[];
};

export type Catalogs = {
  institutions: Institution[];
  instrumentTypes: CatalogItem[];
  analysisTypes: CatalogItem[];
  microorganisms: Microorganism[];
  researchers: Researcher[];
  institutionInstruments: InstitutionInstrument[];
  researcherKeywords?: string[];
  instrumentCatalog?: { manufacturer: string; instrument_type_id: number; model: string }[];
  institutionAnalyses: InstitutionAnalysis[];
};

/** Every entity kind that can be opened in the detail panel. */
export type EntityKind =
  | "institution"
  | "researcher"
  | "instrument"
  | "analysis"
  | "microorganism"
  | "instrument-type"
  | "analysis-type";

export type EntityRef = {
  kind: EntityKind;
  id: number;
};

/** The records an administrator can create from the side panel. */
export type CreatableKind = "institution" | "researcher" | "instrument" | "analysis" | "microorganism";

/** A form for a new record, opened in the side panel like a record itself. */
export type CreateRequest = {
  create: CreatableKind;
  /** The institution a new owned record belongs to, when it was started from one. */
  institutionId?: number;
};

/** What one page of the side panel shows: a record, or a form for a new one. */
export type PanelEntry = EntityRef | CreateRequest;

export type InstitutionRef = {
  id: number;
  name: string;
  city: string;
  country: string;
  status: string;
};

export type TypeRef = {
  id: number;
  name: string;
  description: string | null;
};

export type InstrumentRef = {
  id: number;
  display_name: string | null;
  type_name: string;
  manufacturer: string | null;
  model: string | null;
  status: string;
  usage: string | null;
};

export type AnalysisRef = {
  id: number;
  public_name: string | null;
  type_name: string;
  availability: string;
  turnaround_days: number | null;
  role: string | null;
  usage: string | null;
  institution: InstitutionRef | null;
  /** Under its institution only: connections it lacks, so some searches miss it. */
  missing?: ("unavailable" | "instrument" | "target")[] | null;
};

export type TargetRef = {
  id: number;
  scientific_name: string;
  common_name: string | null;
};

export type PersonRef = {
  id: number;
  full_name: string;
  title: string | null;
  status: string;
  role: string | null;
  institution: InstitutionRef | null;
};

export type InstitutionDetailView = {
  id: number;
  name: string;
  slug: string;
  description: string | null;
  address: string | null;
  city: string;
  country: string;
  website: string | null;
  contact_email: string | null;
  status: string;
  latitude: number | null;
  longitude: number | null;
  /** The pin was placed by hand, so an address change does not move it. */
  location_manual: boolean;
  instruments: InstrumentRef[];
  analyses: AnalysisRef[];
  researchers: PersonRef[];
};

export type ResearcherDetailView = {
  id: number;
  full_name: string;
  title: string | null;
  email: string | null;
  orcid: string | null;
  expertise: string | null;
  keywords?: string[];
  status: string;
  institution: InstitutionRef;
  analyses: AnalysisRef[];
};

export type InstrumentDetailView = {
  id: number;
  display_name: string | null;
  manufacturer: string | null;
  model: string | null;
  status: string;
  access_notes: string | null;
  instrument_type: TypeRef;
  institution: InstitutionRef;
  analyses: AnalysisRef[];
};

export type AnalysisDetailView = {
  id: number;
  public_name: string | null;
  description: string | null;
  turnaround_days: number | null;
  availability: string;
  analysis_type: TypeRef;
  institution: InstitutionRef;
  instruments: InstrumentRef[];
  targets: TargetRef[];
  researchers: PersonRef[];
};

export type MicroorganismDetailView = {
  id: number;
  scientific_name: string;
  common_name: string | null;
  description: string | null;
  analyses: AnalysisRef[];
};

export type InstrumentTypeDetailView = {
  id: number;
  name: string;
  description: string | null;
  instruments: InstrumentRef[];
  institutions: InstitutionRef[];
};

export type AnalysisTypeDetailView = {
  id: number;
  name: string;
  description: string | null;
  analyses: AnalysisRef[];
  institutions: InstitutionRef[];
};

export type EntityDetail =
  | { kind: "institution"; data: InstitutionDetailView }
  | { kind: "researcher"; data: ResearcherDetailView }
  | { kind: "instrument"; data: InstrumentDetailView }
  | { kind: "analysis"; data: AnalysisDetailView }
  | { kind: "microorganism"; data: MicroorganismDetailView }
  | { kind: "instrument-type"; data: InstrumentTypeDetailView }
  | { kind: "analysis-type"; data: AnalysisTypeDetailView };
