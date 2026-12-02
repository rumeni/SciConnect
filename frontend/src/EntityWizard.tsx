/**
 * Building an institution one step at a time: the institution itself, then
 * what it owns (instruments), the organisms the catalog knows, the people it
 * employs, and finally the analyses it offers, each tied to the instruments,
 * organisms and researchers entered before it.
 *
 * Every step lists what is already there, so the same screens add, change and
 * delete records of an institution that already exists.
 */
import { KeyboardEvent, ReactNode, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { institutionOptionLabel } from "./adminCatalog";
import { CreateForm, Input, Select } from "./form";
import { useT, type MessageKey, type Translate } from "./i18n";
import { CurrentConnections } from "./Removal";
import type {
  Catalogs,
  CatalogItem,
  EntityKind,
  InstitutionAnalysis,
  InstitutionDetailView,
  InstitutionInstrument,
  Microorganism,
  Researcher,
} from "./types";

const blank = (value: string) => (value.trim() === "" ? null : value.trim());
const text = (value: string | null | undefined) => value ?? "";

type StepId = "institution" | "instruments" | "organisms" | "researchers" | "analyses" | "review";

const STEPS: { id: StepId; label: MessageKey }[] = [
  { id: "institution", label: "wizard.step.institution" },
  { id: "instruments", label: "wizard.step.instruments" },
  { id: "organisms", label: "wizard.step.organisms" },
  { id: "researchers", label: "wizard.step.researchers" },
  { id: "analyses", label: "wizard.step.analyses" },
  { id: "review", label: "wizard.step.review" },
];

const NEW = "new";

/** A stored status value in the tab's language; unknown values are shown as stored. */
function statusLabel(t: Translate, value: string): string {
  const key = `status.${value}` as MessageKey;
  const said = t(key);
  return said === key ? value : said;
}

/** The fixed vocabulary a select offers, each option named in the tab's language. */
function options(t: Translate, keys: MessageKey[], values: string[]) {
  return values.map((value, index) => (
    <option key={value} value={value}>
      {t(keys[index])}
    </option>
  ));
}

export function EntityWizard({
  catalogs,
  onChanged,
}: {
  catalogs: Catalogs;
  onChanged: () => void;
}) {
  const t = useT();
  const [institutionKey, setInstitutionKey] = useState<string>(NEW);
  const [step, setStep] = useState(0);
  const institutionId = institutionKey === NEW ? null : Number(institutionKey);
  const top = useRef<HTMLOListElement>(null);
  const firstRender = useRef(true);

  // A new step starts at its top, not wherever the previous one was scrolled to.
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    const steps = top.current;
    if (steps && steps.getBoundingClientRect().top < 0) {
      steps.scrollIntoView({ block: "start", behavior: "smooth" });
    }
  }, [step]);

  const choose = (key: string) => {
    setInstitutionKey(key);
    setStep(0);
  };

  const counts: Partial<Record<StepId, number>> = institutionId
    ? {
        instruments: catalogs.institutionInstruments.filter(
          (item) => item.institution_id === institutionId,
        ).length,
        researchers: catalogs.researchers.filter((item) => item.institution_id === institutionId)
          .length,
        analyses: catalogs.institutionAnalyses.filter(
          (item) => item.institution_id === institutionId,
        ).length,
      }
    : {};

  const current = STEPS[step].id;

  return (
    <div className="wizard">
      <div className="picker">
        <Select
          label={t("wizard.pickInstitution")}
          value={institutionKey}
          onChange={choose}
          placeholder={null}
        >
          <option value={NEW}>{t("wizard.newInstitution")}</option>
          {catalogs.institutions.map((item) => (
            <option key={item.id} value={item.id}>
              {institutionOptionLabel(item, t)}
            </option>
          ))}
        </Select>
      </div>

      <ol ref={top} className="wizard-steps" aria-label={t("wizard.progress")}>
        {STEPS.map((item, index) => {
          const locked = index > 0 && institutionId === null;
          const count = counts[item.id];
          return (
            <li key={item.id}>
              <button
                type="button"
                className={`wizard-step${index === step ? " current" : ""}${
                  index < step ? " passed" : ""
                }`}
                aria-current={index === step ? "step" : undefined}
                aria-label={`${index + 1}. ${t(item.label)}${
                  count !== undefined ? ` (${count})` : ""
                }`}
                disabled={locked}
                onClick={() => setStep(index)}
              >
                <span className="wizard-step-number">{index + 1}</span>
                <span className="wizard-step-label">{t(item.label)}</span>
                {count !== undefined && <span className="wizard-step-count">{count}</span>}
              </button>
            </li>
          );
        })}
      </ol>

      <div className="wizard-panel">
        {current === "institution" && (
          <InstitutionStep
            key={institutionKey}
            institutionId={institutionId}
            onSaved={(id, created) => {
              onChanged();
              if (created) {
                setInstitutionKey(String(id));
                setStep(1);
              }
            }}
          />
        )}
        {institutionId !== null && current === "instruments" && (
          <InstrumentsStep
            institutionId={institutionId}
            catalogs={catalogs}
            onChanged={onChanged}
          />
        )}
        {institutionId !== null && current === "organisms" && (
          <OrganismsStep catalogs={catalogs} onChanged={onChanged} />
        )}
        {institutionId !== null && current === "researchers" && (
          <ResearchersStep
            institutionId={institutionId}
            catalogs={catalogs}
            onChanged={onChanged}
          />
        )}
        {institutionId !== null && current === "analyses" && (
          <AnalysesStep institutionId={institutionId} catalogs={catalogs} onChanged={onChanged} />
        )}
        {institutionId !== null && current === "review" && (
          <ReviewStep
            institutionId={institutionId}
            catalogs={catalogs}
            onEdit={setStep}
            onFinish={() => choose(NEW)}
          />
        )}
      </div>

      <div className="wizard-nav">
        <button
          type="button"
          className="secondary"
          disabled={step === 0}
          onClick={() => setStep((index) => Math.max(0, index - 1))}
        >
          {t("wizard.previous")}
        </button>
        {step < STEPS.length - 1 && (
          <button
            type="button"
            className="primary"
            disabled={institutionId === null}
            title={institutionId === null ? t("wizard.saveFirst") : undefined}
            onClick={() => setStep((index) => Math.min(STEPS.length - 1, index + 1))}
          >
            {t("wizard.next", { step: t(STEPS[step + 1].label) })}
          </button>
        )}
      </div>
      {institutionId === null && <p className="form-hint">{t("wizard.saveFirst")}</p>}
    </div>
  );
}

// --- Step 1: the institution -------------------------------------------------

function InstitutionStep({
  institutionId,
  onSaved,
}: {
  institutionId: number | null;
  onSaved: (id: number, created: boolean) => void;
}) {
  const t = useT();
  const [loaded, setLoaded] = useState(institutionId === null);
  const [loadError, setLoadError] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [country, setCountry] = useState("");
  const [website, setWebsite] = useState("");
  const [email, setEmail] = useState("");
  const [description, setDescription] = useState("");
  const [address, setAddress] = useState("");
  const [status, setStatus] = useState("active");

  useEffect(() => {
    if (institutionId === null) return;
    let active = true;
    api
      .detail({ kind: "institution", id: institutionId })
      .then((answer) => {
        if (!active || answer.kind !== "institution") return;
        const data: InstitutionDetailView = answer.data;
        setName(data.name);
        setCity(data.city);
        setCountry(data.country);
        setWebsite(text(data.website));
        setEmail(text(data.contact_email));
        setDescription(text(data.description));
        setAddress(text(data.address));
        setStatus(data.status);
        setLoaded(true);
      })
      .catch(() => {
        if (active) setLoadError(t("wizard.loadFailed"));
      });
    return () => {
      active = false;
    };
  }, [institutionId, t]);

  if (!loaded) {
    return (
      <div className="card-form">
        <h3>{t("manage.institution.title")}</h3>
        <p className="empty">{loadError || t("common.loading")}</p>
      </div>
    );
  }

  const editing = institutionId !== null;

  return (
    <CreateForm
      title={editing ? t("wizard.institution.editTitle") : t("wizard.institution.newTitle")}
      hint={t("manage.institution.hint")}
      submitLabel={editing ? t("wizard.saveChanges") : t("wizard.institution.create")}
      onDone={() => undefined}
      onSubmit={async () => {
        const payload = {
          name,
          city,
          country,
          address: blank(address),
          website: blank(website),
          contact_email: blank(email),
          description: blank(description),
          status,
        };
        const saved = editing
          ? await api.updateInstitution(institutionId, payload)
          : await api.createInstitution(payload);
        onSaved(saved.id, !editing);
        if (saved.latitude === null) {
          return t("manage.institution.createdNoMap", { name: saved.name });
        }
        return editing
          ? t("wizard.saved", { name: saved.name })
          : t("manage.institution.created", { name: saved.name });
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
        {options(
          t,
          ["status.active", "status.draft", "status.archived"],
          ["active", "draft", "archived"],
        )}
      </Select>
    </CreateForm>
  );
}

// --- A step that lists records and adds or edits one at a time ---------------

type Row = { id: number; label: string; note?: string };

/** Called once a form has saved; `createdId` names a record that did not exist before. */
type Done = (message: string, createdId?: number) => void;

function RecordStep<T extends { id: number }>({
  title,
  hint,
  emptyMessage,
  records,
  describe,
  removeKind,
  renderForm,
  extra,
  onChanged,
}: {
  title: string;
  hint: string;
  emptyMessage: string;
  records: T[];
  describe: (record: T) => Row;
  /** Which kind of record the delete button removes; leave out to offer no delete. */
  removeKind?: EntityKind;
  renderForm: (record: T | null, done: Done, cancel: () => void) => ReactNode;
  /**
   * What a record needs next, e.g. an analysis's connections. Opened from its
   * row, and straight away for a record just created.
   */
  extra?: (record: T) => ReactNode;
  onChanged: () => void;
}) {
  const t = useT();
  const [editingId, setEditingId] = useState<number | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [notice, setNotice] = useState<{ kind: "ok" | "error"; message: string } | null>(null);
  const [formVersion, setFormVersion] = useState(0);
  const [confirming, setConfirming] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const editing = records.find((record) => record.id === editingId) ?? null;
  const open = records.find((record) => record.id === openId) ?? null;
  const panel = useRef<HTMLElement>(null);

  // A newly opened panel sits below the list, so bring it into view.
  useEffect(() => {
    if (openId !== null && open) panel.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [openId, open]);

  const done: Done = (message, createdId) => {
    setNotice({ kind: "ok", message });
    setEditingId(null);
    setFormVersion((count) => count + 1);
    if (createdId !== undefined && extra) setOpenId(createdId);
    onChanged();
  };

  const remove = async (id: number) => {
    if (!removeKind) return;
    setBusy(id);
    setNotice(null);
    try {
      await api.removeEntity({ kind: removeKind, id });
      setNotice({ kind: "ok", message: t("wizard.removed") });
      if (editingId === id) setEditingId(null);
      if (openId === id) setOpenId(null);
      onChanged();
    } catch (reason) {
      setNotice({
        kind: "error",
        message: reason instanceof Error ? reason.message : t("common.requestFailed"),
      });
    } finally {
      setBusy(null);
      setConfirming(null);
    }
  };

  return (
    <div className="wizard-step-body">
      <div className="wizard-heading">
        <h3>{title}</h3>
        <p className="form-hint">{hint}</p>
      </div>

      {notice && (
        <p className={notice.kind === "ok" ? "form-ok" : "form-error"} role="status">
          {notice.message}
        </p>
      )}

      <div className="wizard-columns">
        <div className="card-form">
          <h3>{t("wizard.existing", { count: records.length })}</h3>
          {records.length === 0 ? (
            <p className="empty">{emptyMessage}</p>
          ) : (
            <ul className="link-list">
              {records.map((record) => {
                const row = describe(record);
                return (
                  <li key={record.id} className="wizard-record">
                    <div className="connection-row">
                      <span>
                        <span className="link-label">{row.label}</span>
                        {row.note && <span className="link-note">{row.note}</span>}
                      </span>
                      <span className="wizard-row-actions">
                        {extra && (
                          <button
                            type="button"
                            className="secondary"
                            aria-expanded={openId === record.id}
                            onClick={() =>
                              setOpenId((current) => (current === record.id ? null : record.id))
                            }
                          >
                            {t("wizard.connections")}
                          </button>
                        )}
                        <button
                          type="button"
                          className="secondary"
                          disabled={editingId === record.id}
                          onClick={() => {
                            setEditingId(record.id);
                            setNotice(null);
                          }}
                        >
                          {t("wizard.edit")}
                        </button>
                        {removeKind &&
                          (confirming === record.id ? (
                            <>
                              <button
                                type="button"
                                className="danger"
                                disabled={busy !== null}
                                onClick={() => void remove(record.id)}
                              >
                                {busy === record.id
                                  ? t("common.deleting")
                                  : t("wizard.confirmDelete")}
                              </button>
                              <button
                                type="button"
                                className="secondary"
                                onClick={() => setConfirming(null)}
                              >
                                {t("common.cancel")}
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              className="danger"
                              disabled={busy !== null}
                              onClick={() => setConfirming(record.id)}
                            >
                              {t("common.delete")}
                            </button>
                          ))}
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div key={`${editingId ?? NEW}-${formVersion}`}>
          {renderForm(editing, done, () => setEditingId(null))}
        </div>
      </div>

      {extra && open && (
        <section ref={panel} className="wizard-extra" aria-label={describe(open).label}>
          <div className="wizard-extra-head">
            <h3>{t("wizard.connectionsFor", { name: describe(open).label })}</h3>
            <button type="button" className="secondary" onClick={() => setOpenId(null)}>
              {t("common.close")}
            </button>
          </div>
          {extra(open)}
        </section>
      )}
    </div>
  );
}

/** Leaves editing a record and goes back to adding a new one. */
function CancelEdit({ editing, onCancel }: { editing: boolean; onCancel: () => void }) {
  const t = useT();
  if (!editing) return null;
  return (
    <button type="button" className="secondary" onClick={onCancel}>
      {t("wizard.cancelEdit")}
    </button>
  );
}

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
}: {
  label: string;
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

  const save = async () => {
    if (!name.trim()) return;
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
    if (event.key === "Escape") setAdding(false);
  };

  return (
    <div className="type-select">
      <Select
        label={label}
        value={value}
        onChange={onChange}
        placeholder={t("manage.pick.type")}
        required
      >
        {offered.map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
      </Select>
      {adding ? (
        <div className="type-select-new">
          <label>
            <span>{t("wizard.newTypeName")}</span>
            <input
              value={name}
              autoFocus
              onChange={(event) => setName(event.target.value)}
              onKeyDown={onKey}
            />
          </label>
          <button type="button" className="primary" disabled={busy} onClick={() => void save()}>
            {busy ? t("common.saving") : t("wizard.addType")}
          </button>
          <button type="button" className="secondary" onClick={() => setAdding(false)}>
            {t("common.cancel")}
          </button>
          {error && <span className="form-error">{error}</span>}
        </div>
      ) : (
        <button type="button" className="link-button" onClick={() => setAdding(true)}>
          {t("wizard.newType")}
        </button>
      )}
    </div>
  );
}

// --- Step 2: instruments -----------------------------------------------------

function InstrumentsStep({
  institutionId,
  catalogs,
  onChanged,
}: {
  institutionId: number;
  catalogs: Catalogs;
  onChanged: () => void;
}) {
  const t = useT();
  const records = catalogs.institutionInstruments.filter(
    (item) => item.institution_id === institutionId,
  );
  const typeName = (id: number) =>
    catalogs.instrumentTypes.find((item) => item.id === id)?.name ?? "";

  return (
    <RecordStep<InstitutionInstrument>
      title={t("wizard.step.instruments")}
      hint={t("wizard.instruments.hint")}
      emptyMessage={t("connect.instrument.empty")}
      records={records}
      removeKind="instrument"
      onChanged={onChanged}
      describe={(item) => ({
        id: item.id,
        label: item.display_name || typeName(item.instrument_type_id),
        note: [
          typeName(item.instrument_type_id),
          item.manufacturer,
          item.model,
          statusLabel(t, item.status),
        ]
          .filter(Boolean)
          .join(" · "),
      })}
      renderForm={(record, done, cancel) => (
        <InstrumentForm
          institutionId={institutionId}
          record={record}
          catalogs={catalogs}
          onChanged={onChanged}
          done={done}
          cancel={cancel}
        />
      )}
    />
  );
}

function InstrumentForm({
  institutionId,
  record,
  catalogs,
  onChanged,
  done,
  cancel,
}: {
  institutionId: number;
  record: InstitutionInstrument | null;
  catalogs: Catalogs;
  onChanged: () => void;
  done: Done;
  cancel: () => void;
}) {
  const t = useT();
  const [typeId, setTypeId] = useState(record ? String(record.instrument_type_id) : "");
  const [displayName, setDisplayName] = useState(text(record?.display_name));
  const [manufacturer, setManufacturer] = useState(text(record?.manufacturer));
  const [model, setModel] = useState(text(record?.model));
  const [status, setStatus] = useState(record?.status ?? "operational");

  return (
    <CreateForm
      title={record ? t("wizard.instrument.editTitle") : t("wizard.instrument.newTitle")}
      submitLabel={record ? t("wizard.saveChanges") : t("manage.instrument.submit")}
      onDone={() => undefined}
      actions={<CancelEdit editing={record !== null} onCancel={cancel} />}
      onSubmit={async () => {
        const fields = {
          instrument_type_id: Number(typeId),
          display_name: blank(displayName),
          manufacturer: blank(manufacturer),
          model: blank(model),
          status,
        };
        if (record) {
          await api.updateInstitutionInstrument(record.id, fields);
          done(t("wizard.instrument.saved"));
        } else {
          await api.createInstitutionInstrument({ ...fields, institution_id: institutionId });
          done(t("manage.instrument.created"));
        }
        return "";
      }}
    >
      <TypeSelect
        label={t("manage.field.instrumentType")}
        types={catalogs.instrumentTypes}
        value={typeId}
        onChange={setTypeId}
        create={(payload) => api.createInstrumentType(payload)}
        onChanged={onChanged}
      />
      <Input label={t("manage.field.displayName")} value={displayName} onChange={setDisplayName} />
      <Input
        label={t("manage.field.manufacturer")}
        value={manufacturer}
        onChange={setManufacturer}
      />
      <Input label={t("manage.field.model")} value={model} onChange={setModel} />
      <Select
        label={t("manage.field.status")}
        value={status}
        onChange={setStatus}
        placeholder={null}
      >
        {options(
          t,
          ["status.operational", "status.maintenance", "status.unavailable", "status.archived"],
          ["operational", "maintenance", "unavailable", "archived"],
        )}
      </Select>
    </CreateForm>
  );
}

// --- Step 3: target organisms ------------------------------------------------

function OrganismsStep({ catalogs, onChanged }: { catalogs: Catalogs; onChanged: () => void }) {
  const t = useT();
  return (
    <RecordStep<Microorganism>
      title={t("wizard.step.organisms")}
      hint={t("wizard.organisms.hint")}
      emptyMessage={t("connect.organism.empty")}
      records={catalogs.microorganisms}
      onChanged={onChanged}
      describe={(item) => ({
        id: item.id,
        label: item.scientific_name,
        note: item.common_name ?? undefined,
      })}
      renderForm={(record, done, cancel) => (
        <OrganismForm record={record} done={done} cancel={cancel} />
      )}
    />
  );
}

function OrganismForm({
  record,
  done,
  cancel,
}: {
  record: Microorganism | null;
  done: Done;
  cancel: () => void;
}) {
  const t = useT();
  const [scientificName, setScientificName] = useState(text(record?.scientific_name));
  const [commonName, setCommonName] = useState(text(record?.common_name));
  const [description, setDescription] = useState(text(record?.description));

  return (
    <CreateForm
      title={record ? t("wizard.organism.editTitle") : t("wizard.organism.newTitle")}
      submitLabel={record ? t("wizard.saveChanges") : t("manage.organism.submit")}
      onDone={() => undefined}
      actions={<CancelEdit editing={record !== null} onCancel={cancel} />}
      onSubmit={async () => {
        const fields = {
          scientific_name: scientificName,
          common_name: blank(commonName),
          description: blank(description),
        };
        const saved = record
          ? await api.updateMicroorganism(record.id, fields)
          : await api.createMicroorganism(fields);
        done(
          record
            ? t("wizard.saved", { name: saved.scientific_name })
            : t("manage.created", { name: saved.scientific_name }),
        );
        return "";
      }}
    >
      <Input
        label={t("manage.field.scientificName")}
        value={scientificName}
        onChange={setScientificName}
        required
      />
      <Input label={t("manage.field.commonName")} value={commonName} onChange={setCommonName} />
      <Input
        label={t("manage.field.description")}
        value={description}
        onChange={setDescription}
      />
    </CreateForm>
  );
}

// --- Step 4: researchers -----------------------------------------------------

function ResearchersStep({
  institutionId,
  catalogs,
  onChanged,
}: {
  institutionId: number;
  catalogs: Catalogs;
  onChanged: () => void;
}) {
  const t = useT();
  const records = catalogs.researchers.filter((item) => item.institution_id === institutionId);

  return (
    <RecordStep<Researcher>
      title={t("wizard.step.researchers")}
      hint={t("wizard.researchers.hint")}
      emptyMessage={t("connect.researcher.empty")}
      records={records}
      removeKind="researcher"
      onChanged={onChanged}
      describe={(item) => ({
        id: item.id,
        label: item.full_name,
        note: [item.title, item.email].filter(Boolean).join(" · ") || undefined,
      })}
      renderForm={(record, done, cancel) => (
        <ResearcherForm
          institutionId={institutionId}
          record={record}
          done={done}
          cancel={cancel}
        />
      )}
    />
  );
}

function ResearcherForm({
  institutionId,
  record,
  done,
  cancel,
}: {
  institutionId: number;
  record: Researcher | null;
  done: Done;
  cancel: () => void;
}) {
  const t = useT();
  const [fullName, setFullName] = useState(text(record?.full_name));
  const [title, setTitle] = useState(text(record?.title));
  const [email, setEmail] = useState(text(record?.email));
  const [orcid, setOrcid] = useState(text(record?.orcid));
  const [expertise, setExpertise] = useState(text(record?.expertise));
  const [status, setStatus] = useState(record?.status ?? "active");

  return (
    <CreateForm
      title={record ? t("wizard.researcher.editTitle") : t("wizard.researcher.newTitle")}
      submitLabel={record ? t("wizard.saveChanges") : t("manage.researcher.submit")}
      onDone={() => undefined}
      actions={<CancelEdit editing={record !== null} onCancel={cancel} />}
      onSubmit={async () => {
        const fields = {
          full_name: fullName,
          title: blank(title),
          email: blank(email),
          orcid: blank(orcid),
          expertise: blank(expertise),
          status,
        };
        const saved = record
          ? await api.updateResearcher(record.id, fields)
          : await api.createResearcher({ ...fields, institution_id: institutionId });
        done(
          record
            ? t("wizard.saved", { name: saved.full_name })
            : t("manage.created", { name: saved.full_name }),
        );
        return "";
      }}
    >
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
      <Select
        label={t("manage.field.status")}
        value={status}
        onChange={setStatus}
        placeholder={null}
      >
        {options(
          t,
          ["status.active", "status.inactive", "status.archived"],
          ["active", "inactive", "archived"],
        )}
      </Select>
    </CreateForm>
  );
}

// --- Step 5: analyses and what each one needs --------------------------------

function AnalysesStep({
  institutionId,
  catalogs,
  onChanged,
}: {
  institutionId: number;
  catalogs: Catalogs;
  onChanged: () => void;
}) {
  const t = useT();
  const records = catalogs.institutionAnalyses.filter(
    (item) => item.institution_id === institutionId,
  );
  const typeName = (id: number) =>
    catalogs.analysisTypes.find((item) => item.id === id)?.name ?? "";

  return (
    <RecordStep<InstitutionAnalysis>
      title={t("wizard.step.analyses")}
      hint={t("wizard.analyses.hint")}
      emptyMessage={t("wizard.analyses.empty")}
      records={records}
      removeKind="analysis"
      onChanged={onChanged}
      describe={(item) => ({
        id: item.id,
        label: item.public_name || typeName(item.analysis_type_id),
        note: [
          typeName(item.analysis_type_id),
          item.turnaround_days ? t("wizard.days", { days: item.turnaround_days }) : null,
          statusLabel(t, item.availability),
        ]
          .filter(Boolean)
          .join(" · "),
      })}
      extra={(item) => (
        <AnalysisConnections analysis={item} catalogs={catalogs} onChanged={onChanged} />
      )}
      renderForm={(record, done, cancel) => (
        <AnalysisForm
          institutionId={institutionId}
          record={record}
          catalogs={catalogs}
          onChanged={onChanged}
          done={done}
          cancel={cancel}
        />
      )}
    />
  );
}

function AnalysisForm({
  institutionId,
  record,
  catalogs,
  onChanged,
  done,
  cancel,
}: {
  institutionId: number;
  record: InstitutionAnalysis | null;
  catalogs: Catalogs;
  onChanged: () => void;
  done: Done;
  cancel: () => void;
}) {
  const t = useT();
  const [typeId, setTypeId] = useState(record ? String(record.analysis_type_id) : "");
  const [publicName, setPublicName] = useState(text(record?.public_name));
  const [turnaround, setTurnaround] = useState(
    record?.turnaround_days ? String(record.turnaround_days) : "",
  );
  const [availability, setAvailability] = useState(record?.availability ?? "available");
  const [description, setDescription] = useState(text(record?.description));

  return (
    <CreateForm
      title={record ? t("wizard.analysis.editTitle") : t("wizard.analysis.newTitle")}
      hint={record ? undefined : t("wizard.analysis.newHint")}
      submitLabel={record ? t("wizard.saveChanges") : t("manage.analysis.submit")}
      onDone={() => undefined}
      actions={<CancelEdit editing={record !== null} onCancel={cancel} />}
      onSubmit={async () => {
        const fields = {
          analysis_type_id: Number(typeId),
          public_name: blank(publicName),
          description: blank(description),
          turnaround_days: turnaround === "" ? null : Number(turnaround),
          availability,
        };
        if (record) {
          await api.updateInstitutionAnalysis(record.id, fields);
          done(t("wizard.analysis.saved"));
        } else {
          const created = await api.createInstitutionAnalysis({
            ...fields,
            institution_id: institutionId,
          });
          done(t("manage.analysis.created"), created.id);
        }
        return "";
      }}
    >
      <TypeSelect
        label={t("manage.field.analysisType")}
        types={catalogs.analysisTypes}
        value={typeId}
        onChange={setTypeId}
        create={(payload) => api.createAnalysisType(payload)}
        onChanged={onChanged}
      />
      <Input label={t("manage.field.publicName")} value={publicName} onChange={setPublicName} />
      <Input
        label={t("manage.field.turnaround")}
        value={turnaround}
        onChange={setTurnaround}
        type="number"
        placeholder={t("manage.field.optional")}
      />
      <Select
        label={t("manage.field.availability")}
        value={availability}
        onChange={setAvailability}
        placeholder={null}
      >
        {options(
          t,
          ["status.available", "status.limited", "status.unavailable", "status.archived"],
          ["available", "limited", "unavailable", "archived"],
        )}
      </Select>
      <Input
        label={t("manage.field.description")}
        value={description}
        onChange={setDescription}
      />
    </CreateForm>
  );
}

/** What one analysis needs: the instruments it uses, what it detects, who runs it. */
function AnalysisConnections({
  analysis,
  catalogs,
  onChanged,
}: {
  analysis: InstitutionAnalysis;
  catalogs: Catalogs;
  onChanged: () => void;
}) {
  const t = useT();
  const [version, setVersion] = useState(0);
  const noteChange = () => {
    setVersion((count) => count + 1);
    onChanged();
  };
  const ownInstruments = catalogs.institutionInstruments.filter(
    (item) => item.institution_id === analysis.institution_id,
  );
  const ownResearchers = catalogs.researchers.filter(
    (item) => item.institution_id === analysis.institution_id,
  );
  const typeName = (id: number) =>
    catalogs.instrumentTypes.find((item) => item.id === id)?.name ?? "";

  return (
    <div className="wizard-connections">
      <LinkForm
        title={t("connect.instrument.title")}
        hint={t("connect.instrument.hint")}
        submitLabel={t("connect.instrument.submit")}
        options={ownInstruments.map((item) => ({
          value: String(item.id),
          label: item.display_name || typeName(item.instrument_type_id),
        }))}
        optionLabel={t("search.instrument")}
        optionPlaceholder={t("manage.pick.instrument")}
        emptyMessage={t("connect.instrument.empty")}
        roles={["required", "optional", "alternative"]}
        roleKeys={["role.required", "role.optional", "role.alternative"]}
        roleLabel={t("manage.field.usage")}
        onSubmit={(id, usage) =>
          api
            .linkInstrument(analysis.id, { institution_instrument_id: Number(id), usage })
            .then(() => t("connect.instrument.done"))
        }
        onChanged={noteChange}
      />
      <LinkForm
        title={t("connect.organism.title")}
        hint={t("connect.organism.hint")}
        submitLabel={t("connect.organism.submit")}
        options={catalogs.microorganisms.map((item) => ({
          value: String(item.id),
          label: item.scientific_name,
        }))}
        optionLabel={t("search.organism")}
        optionPlaceholder={t("manage.pick.organism")}
        emptyMessage={t("connect.organism.empty")}
        onSubmit={(id) =>
          api
            .linkTarget(analysis.id, { microorganism_id: Number(id) })
            .then(() => t("connect.organism.done"))
        }
        onChanged={noteChange}
      />
      <LinkForm
        title={t("connect.researcher.title")}
        hint={t("connect.researcher.hint")}
        submitLabel={t("connect.researcher.submit")}
        options={ownResearchers.map((item) => ({
          value: String(item.id),
          label: item.title ? `${item.full_name} — ${item.title}` : item.full_name,
        }))}
        optionLabel={t("search.researcher")}
        optionPlaceholder={t("manage.pick.researcher")}
        emptyMessage={t("connect.researcher.empty")}
        roles={["lead", "contributor", "contact"]}
        roleKeys={["role.lead", "role.contributor", "role.contact"]}
        roleLabel={t("manage.field.role")}
        onSubmit={(id, role) =>
          api
            .linkResearcher(analysis.id, { researcher_id: Number(id), role })
            .then(() => t("connect.researcher.done"))
        }
        onChanged={noteChange}
      />
      <CurrentConnections analysisId={analysis.id} version={version} onChanged={noteChange} />
    </div>
  );
}

export function LinkForm({
  title,
  hint,
  submitLabel,
  options: choices,
  optionLabel,
  optionPlaceholder,
  emptyMessage,
  roles,
  roleKeys,
  roleLabel,
  onSubmit,
  onChanged,
}: {
  title: string;
  hint: string;
  submitLabel: string;
  options: { value: string; label: string }[];
  optionLabel: string;
  optionPlaceholder: string;
  emptyMessage: string;
  /** The values the API expects, which are never translated. */
  roles?: string[];
  /** How each of those values is shown, in the same order. */
  roleKeys?: MessageKey[];
  roleLabel?: string;
  onSubmit: (id: string, role: string) => Promise<string>;
  onChanged: () => void;
}) {
  const t = useT();
  const [selected, setSelected] = useState("");
  const [role, setRole] = useState(roles?.[0] ?? "");

  if (choices.length === 0) {
    return (
      <div className="card-form">
        <h3>{title}</h3>
        <p className="empty">{emptyMessage}</p>
      </div>
    );
  }

  return (
    <CreateForm
      title={title}
      hint={hint}
      submitLabel={submitLabel}
      onDone={onChanged}
      onSubmit={async () => {
        const message = await onSubmit(selected, role);
        setSelected("");
        return message;
      }}
    >
      <Select
        label={optionLabel}
        value={selected}
        onChange={setSelected}
        placeholder={optionPlaceholder}
        required
      >
        {choices.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </Select>
      {roles && (
        <Select
          label={roleLabel ?? t("manage.field.role")}
          value={role}
          onChange={setRole}
          placeholder={null}
        >
          {roles.map((item, index) => (
            <option key={item} value={item}>
              {roleKeys ? t(roleKeys[index]) : item}
            </option>
          ))}
        </Select>
      )}
    </CreateForm>
  );
}

// --- Step 6: review ----------------------------------------------------------

function ReviewStep({
  institutionId,
  catalogs,
  onEdit,
  onFinish,
}: {
  institutionId: number;
  catalogs: Catalogs;
  onEdit: (step: number) => void;
  onFinish: () => void;
}) {
  const t = useT();
  const [detail, setDetail] = useState<InstitutionDetailView | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .detail({ kind: "institution", id: institutionId })
      .then((answer) => {
        if (active && answer.kind === "institution") setDetail(answer.data);
      })
      .catch(() => {
        if (active) setError(t("wizard.loadFailed"));
      });
    return () => {
      active = false;
    };
  }, [institutionId, catalogs, t]);

  if (!detail) {
    return (
      <div className="card-form">
        <h3>{t("wizard.step.review")}</h3>
        <p className="empty">{error || t("common.loading")}</p>
      </div>
    );
  }

  const sections: { step: number; title: string; items: string[] }[] = [
    {
      step: 1,
      title: t("wizard.step.instruments"),
      items: detail.instruments.map((item) => item.display_name || item.type_name),
    },
    {
      step: 3,
      title: t("wizard.step.researchers"),
      items: detail.researchers.map((item) => item.full_name),
    },
    {
      step: 4,
      title: t("wizard.step.analyses"),
      items: detail.analyses.map((item) => item.public_name || item.type_name),
    },
  ];

  return (
    <div className="card-form wizard-review">
      <h3>{detail.name}</h3>
      <p className="form-hint">
        {[detail.address, detail.city, detail.country].filter(Boolean).join(", ")}
        {detail.latitude === null && ` — ${t("wizard.review.noMap")}`}
      </p>
      <div className="wizard-review-grid">
        {sections.map((section) => (
          <div key={section.title}>
            <h4>
              {section.title} <span className="wizard-step-count">{section.items.length}</span>
            </h4>
            {section.items.length === 0 ? (
              <p className="empty">{t("wizard.review.none")}</p>
            ) : (
              <ul>
                {section.items.map((item, index) => (
                  <li key={`${item}-${index}`}>{item}</li>
                ))}
              </ul>
            )}
            <button type="button" className="link-button" onClick={() => onEdit(section.step)}>
              {t("wizard.edit")}
            </button>
          </div>
        ))}
      </div>
      <div className="form-footer">
        <button type="button" className="primary" onClick={onFinish}>
          {t("wizard.finish")}
        </button>
      </div>
    </div>
  );
}
