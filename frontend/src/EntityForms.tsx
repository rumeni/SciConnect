/**
 * The forms that create and edit catalog records, shown inside the side panel.
 *
 * Each form serves both jobs: given `initial` it changes that record, without it
 * it creates a new one. `onSaved` receives the record that now exists, so the
 * panel can move on to it and to what it needs next.
 */
import { KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { api, ApiError, type LinkAck } from "./api";
import { institutionOptionLabel } from "./adminCatalog";
import { SearchSelect } from "./choices";
import { CreateForm, FieldLabel, Input, Select } from "./form";
import { getLang, useT, type MessageKey, type Translate } from "./i18n";
import { matchingInstrumentType, mergeSuggestions, missingReferenceTypes, referenceManufacturers, referenceModels, referenceTypeLabel, referenceTypeName } from "./instrumentReference";
import { PinMap } from "./LocationMap";
import type { Catalogs, CatalogItem, EntityRef, InstitutionDetailView } from "./types";

const blank = (value: string) => (value.trim() === "" ? null : value.trim());
const text = (value: string | null | undefined) => value ?? "";


/** A stored status value in the tab's language; unknown values are shown as stored. */
export function statusLabel(t: Translate, value: string): string {
  const key = `status.${value}` as MessageKey;
  const said = t(key);
  return said === key ? value : said;
}

/** The fixed vocabulary a select offers, each option named in the tab's language. */
function options(t: Translate, values: string[]) {
  return values.map((value) => (
    <option key={value} value={value}>
      {statusLabel(t, value)}
    </option>
  ));
}

/** `unchanged`: the edit was saved without a request, as nothing differed. */
type Saved = (ref: EntityRef, message: string, unchanged?: boolean) => void;

/**
 * On edit, only the fields that differ from the record as it was loaded. Two
 * administrators changing different fields of one record then do not undo each
 * other's work, as sending every field would.
 */
function changed<T extends Record<string, unknown>>(fields: T, initial?: object): Partial<T> {
  if (!initial) return fields;
  const before = initial as Record<string, unknown>;
  // Stored text is compared as the form would send it, so a stray space kept
  // in an old record does not count as a change.
  const stored = (value: unknown) =>
    Array.isArray(value) ? JSON.stringify(value) : typeof value === "string" ? value.trim() || null : (value ?? null);
  return Object.fromEntries(
    Object.entries(fields).filter(([key, value]) => stored(before[key]) !== stored(value)),
  ) as Partial<T>;
}

const isEmpty = (fields: object) => Object.keys(fields).length === 0;

const ADDRESS_FIELDS = ["address", "city", "country"];

type FormProps<T> = {
  initial?: T;
  onSaved: Saved;
  onCancel: () => void;
  onDirty?: () => void;
};

/** Cancel beside the save button. */
function CancelButton({ onCancel }: { onCancel: () => void }) {
  const t = useT();
  return (
    <button type="button" className="secondary" onClick={onCancel}>
      {t("common.cancel")}
    </button>
  );
}

/**
 * The institution a new owned record belongs to: fixed when the form was opened
 * from that institution, chosen here otherwise. It never changes on edit.
 */
function InstitutionChoice({
  catalogs,
  fixed,
  value,
  onChange,
}: {
  catalogs: Catalogs;
  fixed?: number;
  value: string;
  onChange: (value: string) => void;
}) {
  const t = useT();
  if (fixed !== undefined) {
    const owner = catalogs.institutions.find((item) => item.id === fixed);
    return (
      <label>
        <span>{t("manage.field.institution")}</span>
        <input value={owner?.name ?? `#${fixed}`} disabled readOnly />
      </label>
    );
  }
  return (
    <SearchSelect
      label={t("manage.field.institution")}
      value={value}
      onChange={onChange}
      placeholder={t("manage.pick.institution")}
      options={catalogs.institutions.map((item) => ({
        id: item.id,
        label: institutionOptionLabel(item, t),
      }))}
      required
    />
  );
}

// --- Institution -------------------------------------------------------------

export function InstitutionForm({ initial, onSaved, onCancel }: FormProps<InstitutionDetailView>) {
  const t = useT();
  const [name, setName] = useState(text(initial?.name));
  const [city, setCity] = useState(text(initial?.city));
  const [country, setCountry] = useState(text(initial?.country));
  const [website, setWebsite] = useState(text(initial?.website));
  const [email, setEmail] = useState(text(initial?.contact_email));
  const [description, setDescription] = useState(text(initial?.description));
  const [address, setAddress] = useState(text(initial?.address));
  const [status, setStatus] = useState(initial?.status ?? "active");
  const [latitude, setLatitude] = useState(coordinate(initial?.latitude));
  const [longitude, setLongitude] = useState(coordinate(initial?.longitude));
  const [relocate, setRelocate] = useState(false);

  return (
    <CreateForm
      title={initial ? t("panel.edit.institution") : t("panel.create.institution")}
      hint={initial ? undefined : t("manage.institution.hint")}
      submitLabel={initial ? t("panel.saveChanges") : t("manage.institution.submit")}
      onDone={() => undefined}
      actions={<CancelButton onCancel={onCancel} />}
      onSubmit={async () => {
        const fields = {
          name: name.trim(),
          city: city.trim(),
          country: country.trim(),
          address: blank(address),
          website: blank(website),
          contact_email: blank(email),
          description: blank(description),
          status,
        };
        if (!initial) {
          const saved = await api.createInstitution(fields);
          const message =
            saved.latitude === null
              ? t("manage.institution.createdNoMap", { name: saved.name })
              : t("panel.saved", { name: saved.name });
          onSaved({ kind: "institution", id: saved.id }, message);
          return message;
        }
        const pin = relocate
          ? { relocate: true }
          : pinChange(t, latitude, longitude, initial);
        const diff = { ...changed(fields, initial), ...pin };
        if (isEmpty(diff)) {
          const message = t("panel.noChanges");
          onSaved({ kind: "institution", id: initial.id }, message, true);
          return message;
        }
        const saved = await api.updateInstitution(initial.id, diff);
        // Whether this write asked where the address is.
        const looked =
          relocate ||
          (!("latitude" in pin) &&
            !initial.location_manual &&
            ADDRESS_FIELDS.some((key) => key in diff));
        const message = saved.location_stale
          ? t("panel.savedMapStale")
          : looked && saved.latitude === null
            ? t("panel.savedNoMap")
            : !looked && !("latitude" in pin) && ADDRESS_FIELDS.some((key) => key in diff)
              ? t("panel.savedPinKept")
              : t("panel.savedPlain");
        onSaved({ kind: "institution", id: initial.id }, message);
        return message;
      }}
    >
      <Input label={t("manage.field.name")} value={name} onChange={setName} required />
      <Input
        label={t("manage.field.address")}
        value={address}
        onChange={setAddress}
        placeholder={t("manage.field.addressPlaceholder")}
      />
      <Input label={t("manage.field.city")} value={city} onChange={setCity} required />
      <Input label={t("manage.field.country")} value={country} onChange={setCountry} required />
      <Input label={t("manage.field.website")} value={website} onChange={setWebsite} />
      <Input
        label={t("manage.field.contactEmail")}
        value={email}
        onChange={setEmail}
        type="email"
      />
      <Input
        label={t("manage.field.description")}
        value={description}
        onChange={setDescription}
      />
      <Select
        label={t("manage.field.status")}
        value={status}
        onChange={setStatus}
        placeholder={null}
      >
        {options(t, ["active", "draft", "archived"])}
      </Select>
      <p className="form-note">{t("panel.institutionStatusHint")}</p>
      {initial && (
        <fieldset className="pin-picker">
          <legend>{t("panel.pin.title")}</legend>
          <p className="form-hint">
            {initial.latitude === null
              ? t("panel.pin.hintUnplaced")
              : initial.location_manual
                ? t("panel.pin.manualHint")
                : t("panel.pin.hint")}
          </p>
          {relocate ? (
            <p className="form-note">{t("panel.pin.relocating")}</p>
          ) : (
            <>
              <PinMap
                latitude={toNumber(latitude)}
                longitude={toNumber(longitude)}
                onPick={(lat, lng) => {
                  setLatitude(String(lat));
                  setLongitude(String(lng));
                }}
              />
              <div className="pin-fields">
                <Input
                  label={t("panel.pin.latitude")}
                  value={latitude}
                  onChange={setLatitude}
                  type="number"
                  step="any"
                  min={-90}
                  max={90}
                />
                <Input
                  label={t("panel.pin.longitude")}
                  value={longitude}
                  onChange={setLongitude}
                  type="number"
                  step="any"
                  min={-180}
                  max={180}
                />
              </div>
            </>
          )}
          {!relocate && initial.latitude !== null && latitude === "" && longitude === "" && (
            <p className="form-note">{t("panel.pin.clearedNote")}</p>
          )}
          <div className="pin-actions">
            <button
              type="button"
              className="link-button"
              onClick={(event) => {
                setRelocate(!relocate);
                setLatitude(coordinate(initial.latitude));
                setLongitude(coordinate(initial.longitude));
                event.currentTarget.dispatchEvent(new Event("input", { bubbles: true }));
              }}
            >
              {relocate ? t("panel.pin.placeByHand") : t("panel.pin.relocate")}
            </button>
            {!relocate && (latitude !== "" || longitude !== "") && (
              <button
                type="button"
                className="link-button"
                onClick={(event) => {
                  setLatitude("");
                  setLongitude("");
                  event.currentTarget.dispatchEvent(new Event("input", { bubbles: true }));
                }}
              >
                {t("panel.pin.clear")}
              </button>
            )}
          </div>
        </fieldset>
      )}
    </CreateForm>
  );
}

const coordinate = (value: number | null | undefined) =>
  value === null || value === undefined ? "" : String(value);

const toNumber = (value: string) => {
  const number = value.trim() === "" ? NaN : Number(value);
  return Number.isFinite(number) ? number : null;
};

/**
 * The hand-placed pin, when the editor moved or removed it. Both coordinates
 * go together: a half-filled pair is refused here rather than by the server.
 */
function pinChange(
  t: Translate,
  latitude: string,
  longitude: string,
  initial: InstitutionDetailView,
): { latitude?: number | null; longitude?: number | null } {
  const lat = toNumber(latitude);
  const lng = toNumber(longitude);
  const empty = latitude.trim() === "" && longitude.trim() === "";
  // Compared as numbers: 45.0 typed over a stored 45 is no change.
  if (empty ? initial.latitude === null : lat === initial.latitude && lng === initial.longitude) {
    return {};
  }
  if (empty) return { latitude: null, longitude: null };
  if (lat === null || lng === null) throw new Error(t("panel.pin.bothNeeded"));
  return { latitude: lat, longitude: lng };
}

// --- Instrument --------------------------------------------------------------

export type InstrumentValues = {
  id: number;
  instrument_type_id: number;
  display_name: string | null;
  manufacturer: string | null;
  model: string | null;
  access_notes: string | null;
  status: string;
};

export function InstrumentForm({
  initial,
  institutionId,
  catalogs,
  onCatalogChanged,
  onSaved,
  onCancel,
}: FormProps<InstrumentValues> & {
  institutionId?: number;
  catalogs: Catalogs;
  onCatalogChanged: () => void;
}) {
  const t = useT();
  const [owner, setOwner] = useState("");
  const [typeId, setTypeId] = useState(initial ? String(initial.instrument_type_id) : "");
  const [displayName, setDisplayName] = useState(text(initial?.display_name));
  const [manufacturer, setManufacturer] = useState(text(initial?.manufacturer));
  const [model, setModel] = useState(text(initial?.model));
  const [notes, setNotes] = useState(text(initial?.access_notes));
  const [status, setStatus] = useState(initial?.status ?? "operational");

  return (
    <CreateForm
      title={initial ? t("panel.edit.instrument") : t("panel.create.instrument")}
      hint={initial ? undefined : t("panel.create.instrument.hint")}
      submitLabel={initial ? t("panel.saveChanges") : t("manage.instrument.submit")}
      onDone={() => undefined}
      actions={<CancelButton onCancel={onCancel} />}
      onSubmit={async () => {
        const fields = {
          instrument_type_id: Number(typeId),
          display_name: blank(displayName),
          manufacturer: blank(manufacturer),
          model: blank(model),
          access_notes: blank(notes),
          status,
        };
        const diff = changed(fields, initial);
        if (initial && isEmpty(diff)) {
          const message = t("panel.noChanges");
          onSaved({ kind: "instrument", id: initial.id }, message, true);
          return message;
        }
        const saved = initial
          ? await api.updateInstitutionInstrument(initial.id, diff)
          : await api.createInstitutionInstrument({
              ...fields,
              institution_id: institutionId ?? Number(owner),
            });
        const message = initial ? t("panel.savedPlain") : t("manage.instrument.created");
        onSaved({ kind: "instrument", id: saved.id }, message);
        return message;
      }}
    >
      {!initial && (
        <InstitutionChoice
          catalogs={catalogs}
          fixed={institutionId}
          value={owner}
          onChange={setOwner}
        />
      )}
      <TypeSelect
        label={t("manage.field.instrumentType")}
        types={catalogs.instrumentTypes}
        referenceTypes
        value={typeId}
        onChange={setTypeId}
        create={(payload) => api.createInstrumentType(payload)}
        onChanged={onCatalogChanged}
      />
      {initial && typeId !== String(initial.instrument_type_id) && (
        <p className="form-note">{t("panel.typeChangeNote")}</p>
      )}
      <Input label={t("manage.field.displayName")} value={displayName} onChange={setDisplayName} />
      <p className="form-note">{t("panel.instrumentNameHint")}</p>
      <Input
        label={t("manage.field.manufacturer")}
        value={manufacturer}
        onChange={setManufacturer}
        suggestions={mergeSuggestions([...catalogs.institutionInstruments, ...(catalogs.instrumentCatalog ?? [])].map(i => i.manufacturer ?? ""), referenceManufacturers)}
      />
      <Input label={t("manage.field.model")} value={model} onChange={setModel}
        suggestions={mergeSuggestions([...catalogs.institutionInstruments, ...(catalogs.instrumentCatalog ?? [])].map(i => i.model ?? ""), referenceModels)} />
      <Select
        label={t("manage.field.status")}
        value={status}
        onChange={setStatus}
        placeholder={null}
      >
        {options(t, ["operational", "maintenance", "unavailable", "archived"])}
      </Select>
      <Input label={t("panel.field.accessNotes")} value={notes} onChange={setNotes} />
      <p className="form-note">{t("panel.instrumentAccessHint")}</p>
    </CreateForm>
  );
}

// --- Researcher --------------------------------------------------------------

export type ResearcherValues = {
  id: number;
  full_name: string;
  title: string | null;
  email: string | null;
  orcid: string | null;
  expertise: string | null;
  keywords?: string[];
  status: string;
};

export function ResearcherForm({
  initial,
  institutionId,
  catalogs,
  onSaved,
  onCancel,
  onDirty,
}: FormProps<ResearcherValues> & { institutionId?: number; catalogs: Catalogs }) {
  const t = useT();
  const [owner, setOwner] = useState("");
  const [fullName, setFullName] = useState(text(initial?.full_name));
  const [title, setTitle] = useState(text(initial?.title));
  const [email, setEmail] = useState(text(initial?.email));
  const [orcid, setOrcid] = useState(text(initial?.orcid));
  const [expertise, setExpertise] = useState(text(initial?.expertise));
  const [keywords, setKeywords] = useState<string[]>(initial?.keywords ?? []);
  const [keyword, setKeyword] = useState("");
  const keywordListId = useId();
  const keywordOptions = [...new Map([...(catalogs.researcherKeywords ?? []), ...catalogs.researchers.flatMap(r => r.keywords ?? [])].map(k => [k.toLowerCase(), k] as const)).values()];
  const addKeyword = () => {
    const value = keyword.trim();
    if (value && keywords.length < 10 && !keywords.some(k => k.toLowerCase() === value.toLowerCase())) {
      setKeywords([...keywords, value]); setKeyword(""); onDirty?.();
    }
  };
  const [status, setStatus] = useState(initial?.status ?? "active");

  return (
    <CreateForm
      title={initial ? t("panel.edit.researcher") : t("panel.create.researcher")}
      hint={initial ? undefined : t("panel.create.researcher.hint")}
      submitLabel={initial ? t("panel.saveChanges") : t("manage.researcher.submit")}
      onDone={() => undefined}
      actions={<CancelButton onCancel={onCancel} />}
      onSubmit={async () => {
        const pending = keyword.trim();
        const nextKeywords = pending && !keywords.some(k => k.toLowerCase() === pending.toLowerCase()) ? [...keywords, pending] : keywords;
        if (nextKeywords.length > 10) throw new Error(t("panel.keywordLimit"));
        const fields = {
          full_name: fullName.trim(),
          title: blank(title),
          email: blank(email),
          orcid: blank(orcid),
          expertise: blank(expertise),
          keywords: nextKeywords,
          status,
        };
        const diff = changed(fields, initial);
        if (initial && isEmpty(diff)) {
          const message = t("panel.noChanges");
          onSaved({ kind: "researcher", id: initial.id }, message, true);
          return message;
        }
        const saved = initial
          ? await api.updateResearcher(initial.id, diff)
          : await api.createResearcher({
              ...fields,
              institution_id: institutionId ?? Number(owner),
            });
        const message = initial
          ? t("panel.savedPlain")
          : t("panel.saved", { name: saved.full_name });
        onSaved({ kind: "researcher", id: saved.id }, message);
        return message;
      }}
    >
      {!initial && (
        <InstitutionChoice
          catalogs={catalogs}
          fixed={institutionId}
          value={owner}
          onChange={setOwner}
        />
      )}
      <Input label={t("manage.field.fullName")} value={fullName} onChange={setFullName} required />
      <Input
        label={t("manage.field.title")}
        value={title}
        onChange={setTitle}
        placeholder={t("manage.field.titlePlaceholder")}
      />
      <Input label={t("manage.field.email")} value={email} onChange={setEmail} type="email" />
      <Input
        label={t("manage.field.orcid")}
        value={orcid}
        onChange={setOrcid}
        placeholder="0000-0002-…"
      />
      <Input label={t("manage.field.expertise")} value={expertise} onChange={setExpertise} />
      <label><span>{t("manage.field.keywords")} ({keywords.length}/10)</span>
        <input list={keywordListId} value={keyword} maxLength={100} disabled={keywords.length >= 10} onChange={e => setKeyword(e.target.value)} onKeyDown={e => { if(e.key === "Enter"){e.preventDefault();addKeyword();} }} />
        <datalist id={keywordListId}>{keywordOptions.map(k => <option key={k} value={k} />)}</datalist>
      </label>
      <button type="button" disabled={!keyword.trim() || keywords.length >= 10} onClick={addKeyword}>{t("panel.addKeyword")}</button>
      <div>{keywords.map(k => <button type="button" key={k} aria-label={t("panel.removeKeyword", {keyword: k})} onClick={() => { setKeywords(keywords.filter(v => v !== k)); onDirty?.(); }}>{k} ×</button>)}</div>
      <Select
        label={t("manage.field.status")}
        value={status}
        onChange={setStatus}
        placeholder={null}
      >
        {options(t, ["active", "inactive", "archived"])}
      </Select>
    </CreateForm>
  );
}

// --- Analysis offering -------------------------------------------------------

export type AnalysisValues = {
  id: number;
  analysis_type_id: number;
  public_name: string | null;
  description: string | null;
  turnaround_days: number | null;
  availability: string;
};

export function AnalysisForm({
  initial,
  institutionId,
  catalogs,
  onCatalogChanged,
  onSaved,
  onCancel,
}: FormProps<AnalysisValues> & {
  institutionId?: number;
  catalogs: Catalogs;
  onCatalogChanged: () => void;
}) {
  const t = useT();
  const [owner, setOwner] = useState("");
  const [typeId, setTypeId] = useState(initial ? String(initial.analysis_type_id) : "");
  const [publicName, setPublicName] = useState(text(initial?.public_name));
  const [turnaround, setTurnaround] = useState(
    initial?.turnaround_days ? String(initial.turnaround_days) : "",
  );
  const [availability, setAvailability] = useState(initial?.availability ?? "available");
  const [description, setDescription] = useState(text(initial?.description));

  return (
    <CreateForm
      title={initial ? t("panel.edit.analysis") : t("panel.create.analysis")}
      hint={initial ? undefined : t("panel.create.analysis.hint")}
      submitLabel={initial ? t("panel.saveChanges") : t("manage.analysis.submit")}
      onDone={() => undefined}
      actions={<CancelButton onCancel={onCancel} />}
      onSubmit={async () => {
        const fields = {
          analysis_type_id: Number(typeId),
          public_name: blank(publicName),
          description: blank(description),
          turnaround_days: turnaround === "" ? null : Number(turnaround),
          availability,
        };
        const diff = changed(fields, initial);
        if (initial && isEmpty(diff)) {
          const message = t("panel.noChanges");
          onSaved({ kind: "analysis", id: initial.id }, message, true);
          return message;
        }
        const saved = initial
          ? await api.updateInstitutionAnalysis(initial.id, diff)
          : await api.createInstitutionAnalysis({
              ...fields,
              institution_id: institutionId ?? Number(owner),
            });
        const message = initial ? t("panel.savedPlain") : t("manage.analysis.created");
        onSaved({ kind: "analysis", id: saved.id }, message);
        return message;
      }}
    >
      {!initial && (
        <InstitutionChoice
          catalogs={catalogs}
          fixed={institutionId}
          value={owner}
          onChange={setOwner}
        />
      )}
      <TypeSelect
        label={t("manage.field.analysisType")}
        addLabel={t("panel.addAnalysisType")}
        types={catalogs.analysisTypes}
        value={typeId}
        onChange={setTypeId}
        create={(payload) => api.createAnalysisType(payload)}
        onChanged={onCatalogChanged}
      />
      <Input label={t("manage.field.publicName")} value={publicName} onChange={setPublicName} />
      <Input
        label={t("manage.field.turnaround")}
        value={turnaround}
        onChange={setTurnaround}
        type="number"
        min={1}
        step={1}
        placeholder={t("manage.field.optional")}
      />
      <Select
        label={t("manage.field.availability")}
        value={availability}
        onChange={setAvailability}
        placeholder={null}
      >
        {!["available", "unavailable"].includes(availability) && <option value={availability}>{statusLabel(t, availability)} ({t("panel.legacyStatus")})</option>}
        {options(t, ["available", "unavailable"])}
      </Select>
      <Input
        label={t("manage.field.description")}
        value={description}
        onChange={setDescription}
      />
    </CreateForm>
  );
}

// --- Microorganism -----------------------------------------------------------

export type MicroorganismValues = {
  id: number;
  scientific_name: string;
  common_name: string | null;
  description: string | null;
};

export function MicroorganismForm({ initial, onSaved, onCancel, catalogs, onOpenExisting }: FormProps<MicroorganismValues> & { catalogs?: Catalogs; onOpenExisting?: (ref: EntityRef, hasDraft: boolean) => void }) {
  const t = useT();
  const [scientificName, setScientificName] = useState(text(initial?.scientific_name));
  const [commonName, setCommonName] = useState(text(initial?.common_name));
  const [existingOrganism, setExistingOrganism] = useState("");
  const [description, setDescription] = useState(text(initial?.description));

  return (
    <CreateForm
      title={initial ? t("panel.edit.microorganism") : t("panel.create.microorganism")}
      hint={initial ? undefined : t("panel.create.microorganism.hint")}
      submitLabel={initial ? t("panel.saveChanges") : t("manage.organism.submit")}
      onDone={() => undefined}
      actions={<CancelButton onCancel={onCancel} />}
      onSubmit={async () => {
        const fields = {
          scientific_name: scientificName.trim(),
          common_name: initial ? blank(commonName) : null,
          description: blank(description),
        };
        const diff = changed(fields, initial);
        if (initial && isEmpty(diff)) {
          const message = t("panel.noChanges");
          onSaved({ kind: "microorganism", id: initial.id }, message, true);
          return message;
        }
        const saved = initial
          ? await api.updateMicroorganism(initial.id, diff)
          : await api.createMicroorganism(fields);
        const message = initial
          ? t("panel.savedPlain")
          : t("panel.saved", { name: saved.scientific_name });
        onSaved({ kind: "microorganism", id: saved.id }, message);
        return message;
      }}
    >
      {!initial && catalogs && <SearchSelect label={t("search.organism")} value={existingOrganism} onChange={setExistingOrganism} placeholder={t("manage.pick.organism")} options={catalogs.microorganisms.map(o => ({id:o.id,label:o.scientific_name}))} />}
      {!initial && existingOrganism && <button type="button" onClick={() => onOpenExisting?.({kind: "microorganism", id: Number(existingOrganism)}, Boolean(scientificName.trim() || description.trim()))}>{t("panel.openExisting")}</button>}
      <Input
        label={t("manage.field.scientificName")}
        value={scientificName}
        onChange={setScientificName}
        required
      />
      {initial?.common_name && <Input label={t("manage.field.commonName")} value={commonName} onChange={setCommonName} />}
      <Input
        label={t("manage.field.notes")}
        value={description}
        onChange={setDescription}
      />
    </CreateForm>
  );
}

// --- Type select with an inline "add a type" ---------------------------------

/**
 * A type select with a way to add a missing type on the spot, so a new kind
 * of instrument or analysis does not send the user to another screen.
 */
function TypeSelect({
  label,
  types,
  value,
  onChange,
  create,
  onChanged,
  addLabel,
  referenceTypes = false,
}: {
  label: string;
  referenceTypes?: boolean;
  addLabel?: string;
  types: CatalogItem[];
  value: string;
  onChange: (value: string) => void;
  create: (payload: unknown) => Promise<CatalogItem>;
  onChanged: () => void;
}) {
  const t = useT();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // A type just created is offered before the catalog refresh brings it back.
  const [fresh, setFresh] = useState<CatalogItem[]>([]);
  const offered = [...types, ...fresh.filter((item) => !types.some((type) => type.id === item.id))];
  const references = referenceTypes ? missingReferenceTypes(offered) : [];
  const newTypeField = useRef<HTMLInputElement>(null);
  const matchingType = referenceTypes && name.trim() ? matchingInstrumentType(name, offered) : undefined;

  const save = async () => {
    if (busy) return;
    if (!name.trim()) {
      newTypeField.current?.setCustomValidity(t("common.requiredField"));
      newTypeField.current?.reportValidity();
      return;
    }
    if (matchingType) return; // Reuse the existing type, not a second alias ID.
    setBusy(true);
    setError("");
    try {
      const created = await create({ name: name.trim() });
      setFresh((list) => [...list, created]);
      onChange(String(created.id));
      setName("");
      setAdding(false);
      onChanged();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t("common.requestFailed"));
    } finally {
      setBusy(false);
    }
  };

  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    // Enter here names the new type; it must not submit the record's form.
    if (event.key === "Enter") {
      event.preventDefault();
      void save();
    }
    if (event.key === "Escape") {
      // Escape would otherwise close the whole panel.
      event.stopPropagation();
      setAdding(false);
    }
  };

  return (
    <div className="type-select">
      <SearchSelect
        label={label}
        value={value}
        onChange={(id) => {
          if (busy) return;
          const suggested = references.find(item => id === "reference:" + item.name);
          if (suggested) {
            onChange("");
            setName(suggested.name);
            setAdding(true);
            setError("");
          } else {
            onChange(id);
            setAdding(false);
          }
        }}
        placeholder={t("manage.pick.type")}
        options={[
          ...offered.map((item) => ({ id: String(item.id), label: referenceTypes ? referenceTypeLabel(item.name, getLang()) : item.name, selectedLabel: referenceTypes ? referenceTypeName(item.name, getLang()) : item.name })),
          ...references.map(item => ({
            id: "reference:" + item.name,
            label: referenceTypeLabel(item.name, getLang()),
            selectedLabel: referenceTypeName(item.name, getLang()),
          })),
        ]}
        required
      />
      {adding ? (
        <div className="type-select-new">
          <label>
            <FieldLabel label={t("panel.newTypeName")} required />
            <input
              ref={newTypeField}
              aria-label={t("panel.newTypeName")}
              required
              value={name}
              autoFocus
              onChange={(event) => { event.currentTarget.setCustomValidity(""); setName(event.target.value); }}
              onInvalid={(event) => { if (!name.trim()) event.currentTarget.setCustomValidity(t("common.requiredField")); }}
              onKeyDown={onKey}
            />
          </label>
          <button type="button" className="primary" disabled={busy || !!matchingType} onClick={() => void save()}>
            {busy ? t("common.saving") : t("panel.addType")}
          </button>
          {matchingType && (
            <span role="status" className="form-error">
              {t("panel.typeAlreadyExists", {name: matchingType.name})}
            </span>
          )}
          <button type="button" className="secondary" onClick={() => setAdding(false)}>
            {t("common.cancel")}
          </button>
          {error && <span className="form-error">{error}</span>}
        </div>
      ) : (
        <button type="button" className="link-button" onClick={() => setAdding(true)}>
          {addLabel ?? t("panel.newType")}
        </button>
      )}
    </div>
  );
}

// --- Connecting an analysis offering -----------------------------------------

/** What an offering needs to be found: the instruments it uses, what it detects, who runs it. */
export function AnalysisLinks({
  analysisId,
  institutionId,
  linked,
  catalogs,
  onLinked,
  detailRevision,
  latestDetailRequest,
}: {
  detailRevision: number;
  latestDetailRequest: () => number;
  analysisId: number;
  institutionId: number;
  /** Ids already connected, which are not offered again. */
  linked: { instruments: number[]; targets: number[]; researchers: number[] };
  catalogs: Catalogs;
  onLinked: () => void;
}) {
  const t = useT();
  const typeName = (id: number) =>
    catalogs.instrumentTypes.find((item) => item.id === id)?.name ?? "";
  const instruments = catalogs.institutionInstruments.filter(
    (item) => item.institution_id === institutionId && !linked.instruments.includes(item.id),
  );
  const researchers = catalogs.researchers.filter(
    (item) => item.institution_id === institutionId && !linked.researchers.includes(item.id),
  );
  const organisms = catalogs.microorganisms.filter((item) => !linked.targets.includes(item.id));

  return (
    <div className="panel-links">
      <LinkForm
        title={t("connect.instrument.title")}
        hint={t("connect.instrument.hint")}
        submitLabel={t("connect.instrument.submit")}
        options={instruments.map((item) => ({
          value: String(item.id),
          label: item.display_name || referenceTypeLabel(typeName(item.instrument_type_id), getLang()),
          selectedLabel: item.display_name || referenceTypeName(typeName(item.instrument_type_id), getLang()),
          // Keep the untranslated type identity for Undo, even after the option disappears.
          referenceName: item.display_name ? undefined : typeName(item.instrument_type_id),
        }))}
        optionLabel={t("search.instrument")}
        optionPlaceholder={t("manage.pick.instrument")}
        emptyMessage={t("panel.links.noInstruments")}
        onSubmit={(id) =>
          api
            .linkInstrument(analysisId, { institution_instrument_id: Number(id), usage: "required" })
        }
        successKey="connect.instrument.done"
        linkedIds={linked.instruments}
        detailRevision={detailRevision}
        latestDetailRequest={latestDetailRequest}
        onUndo={(id, generation) => api.unlinkInstrument(analysisId, Number(id), generation)}
        onChanged={onLinked}
      />
      <LinkForm
        title={t("connect.organism.title")}
        hint={t("connect.organism.hint")}
        submitLabel={t("connect.organism.submit")}
        options={organisms.map((item) => ({
          value: String(item.id),
          label: item.scientific_name,
        }))}
        optionLabel={t("search.organism")}
        optionPlaceholder={t("manage.pick.organism")}
        emptyMessage={t("panel.links.noOrganisms")}
        onSubmit={(id) =>
          api
            .linkTarget(analysisId, { microorganism_id: Number(id) })
        }
        successKey="connect.organism.done"
        linkedIds={linked.targets}
        detailRevision={detailRevision}
        latestDetailRequest={latestDetailRequest}
        onUndo={(id, generation) => api.unlinkTarget(analysisId, Number(id), generation)}
        onChanged={onLinked}
      />
      <LinkForm
        title={t("connect.researcher.title")}
        hint={t("connect.researcher.hint")}
        submitLabel={t("connect.researcher.submit")}
        options={researchers.map((item) => ({
          value: String(item.id),
          label: item.title ? `${item.full_name} — ${item.title}` : item.full_name,
        }))}
        optionLabel={t("search.researcher")}
        optionPlaceholder={t("manage.pick.researcher")}
        emptyMessage={t("panel.links.noResearchers")}
        roles={["lead", "contributor", "contact"]}
        roleLabel={t("manage.field.role")}
        onSubmit={(id, role) =>
          api
            .linkResearcher(analysisId, { researcher_id: Number(id), role })
        }
        successKey="connect.researcher.done"
        linkedIds={linked.researchers}
        detailRevision={detailRevision}
        latestDetailRequest={latestDetailRequest}
        onUndo={(id, generation) => api.unlinkResearcher(analysisId, Number(id), generation)}
        onChanged={onLinked}
      />
    </div>
  );
}

export function MicroorganismLinks({organismId, linked, catalogs, onLinked, detailRevision, latestDetailRequest}: {
  detailRevision: number;
  latestDetailRequest: () => number;
  organismId: number;
  linked: number[];
  catalogs: Catalogs;
  onLinked: () => void;
}) {
  const t = useT();
  return (
    <LinkForm
      title={t("connect.targetAnalysis.title")}
      hint={t("connect.targetAnalysis.hint")}
      submitLabel={t("connect.targetAnalysis.submit")}
      options={catalogs.institutionAnalyses.filter(a => !linked.includes(a.id)).map(a => ({
        value: String(a.id),
        label: [a.public_name || catalogs.analysisTypes.find(type => type.id === a.analysis_type_id)?.name || String(a.id),
          catalogs.institutions.find(i => i.id === a.institution_id)?.name].filter(Boolean).join(" — "),
      }))}
      optionLabel={t("search.analysis")}
      optionPlaceholder={t("manage.pick.analysis")}
      emptyMessage={t("connect.targetAnalysis.empty")}
      onSubmit={id => api.linkTarget(Number(id), {microorganism_id: organismId})}
      successKey="connect.targetAnalysis.done"
      linkedIds={linked}
      detailRevision={detailRevision}
        latestDetailRequest={latestDetailRequest}
      onUndo={(id, generation) => api.unlinkTarget(Number(id), organismId, generation)}
      onChanged={onLinked}
    />
  );
}

function LinkForm({
  title,
  hint,
  submitLabel,
  options: choices,
  optionLabel,
  optionPlaceholder,
  emptyMessage,
  roles,
  roleLabel,
  onSubmit,
  onUndo,
  onChanged,
  successKey,
  linkedIds,
  detailRevision,
  latestDetailRequest,
}: {
  title: string;
  hint: string;
  submitLabel: string;
  options: { value: string; label: string; selectedLabel?: string; referenceName?: string }[];
  optionLabel: string;
  optionPlaceholder: string;
  emptyMessage: string;
  /** The values the API expects, which are never translated. */
  roles?: string[];
  roleLabel?: string;
  onSubmit: (id: string, role: string) => Promise<LinkAck>;
  onUndo: (id: string, generation: string) => Promise<unknown>;
  successKey: MessageKey;
  linkedIds: number[];
  detailRevision: number;
  latestDetailRequest: () => number;
  onChanged: () => void;
}) {
  const t = useT();
  const [selected, setSelected] = useState("");
  const [role, setRole] = useState(roles?.[0] ?? "");

  const [lastLinked, setLastLinked] = useState<{id: string; label: string; referenceName?: string; generation: string; revision: number} | null>(null);
  const [message, setMessage] = useState<MessageKey | null>(null);
  const [undoError, setUndoError] = useState("");
  const [undoBusy, setUndoBusy] = useState(false);
  const [linkBusy, setLinkBusy] = useState(false);
  const busyRef = useRef(false);
  const linked = lastLinked && linkedIds.includes(Number(lastLinked.id));
  const optimistic = lastLinked && detailRevision <= lastLinked.revision;
  const available = choices.filter(item => !optimistic || item.value !== lastLinked?.id);
  const canUndo = lastLinked && (optimistic || linked) && /^[0-9a-f]{32}$/.test(lastLinked.generation);

  useEffect(() => {
    if (lastLinked && !optimistic && !linked) {
      setLastLinked(null);
      setMessage(previous => previous === successKey ? null : previous);
    }
  }, [lastLinked, optimistic, linked, successKey]);

  const undo = async () => {
    if (!lastLinked || !canUndo || busyRef.current) return;
    busyRef.current = true;
    setUndoBusy(true);
    setUndoError("");
    setMessage(null);
    try {
      await onUndo(lastLinked.id, lastLinked.generation);
      setLastLinked(null);
      setMessage("connect.undone");
      onChanged();
    } catch (reason) {
      if (reason instanceof ApiError && (reason.status === 409 || reason.status === 404)) {
        setLastLinked(null);
        setMessage("connect.stale");
        onChanged();
      } else {
        setUndoError(reason instanceof Error ? reason.message : t("common.requestFailed"));
      }
    } finally {
      busyRef.current = false;
      setUndoBusy(false);
    }
  };

  return (
    <div>
      {available.length === 0 ? (
        <div className="card-form">
          <h3>{title}</h3>
          <p className="empty">{emptyMessage}</p>
        </div>
      ) : (
    <CreateForm
      title={title}
      hint={hint}
      submitLabel={submitLabel}
      onDone={onChanged}
      showSuccess={false}
      disabled={undoBusy}
      onSubmit={async () => {
        if (busyRef.current || !available.some(item => item.value === selected)) {
          throw new Error(t("choice.pickFromList"));
        }
        busyRef.current = true;
        setLinkBusy(true);
        setUndoError("");
        setMessage(null);
        try {
          const option = available.find(item => item.value === selected);
          const confirmation = await onSubmit(selected, role);
          // Read the latest *started* request after the POST resolves. Any
          // snapshot from that request or earlier may predate this mutation.
          setLastLinked({
            id: selected,
            label: option?.selectedLabel ?? option?.label ?? selected,
            referenceName: option?.referenceName,
            generation: confirmation.generation,
            revision: latestDetailRequest(),
          });
          setMessage(successKey);
          setSelected("");
          return t(successKey);
        } finally {
          busyRef.current = false;
          setLinkBusy(false);
        }
      }}
    >
      <SearchSelect
        label={optionLabel}
        value={selected}
        onChange={setSelected}
        placeholder={optionPlaceholder}
        options={available.map((item) => ({ id: item.value, label: item.label, selectedLabel: item.selectedLabel }))}
        required
      />
      {roles && (
        <Select
          label={roleLabel ?? t("manage.field.role")}
          value={role}
          onChange={setRole}
          placeholder={null}
        >
          {roles.map((item) => (
            <option key={item} value={item}>
              {t(`role.${item}` as MessageKey)}
            </option>
          ))}
        </Select>
      )}
    </CreateForm>
      )}
        <div className="form-footer">
          <span className={message === "connect.stale" ? "form-error" : "form-ok"} role="status">{message ? t(message) : ""}</span>
          {canUndo && (
            <button type="button" className="secondary" disabled={undoBusy || linkBusy}
              onClick={() => void undo()}>{t("connect.undo")}: {lastLinked.referenceName ? referenceTypeName(lastLinked.referenceName, getLang()) : lastLinked.label}</button>
          )}
          <span className="form-error" role="alert">{undoError}</span>
        </div>
    </div>
  );
}

