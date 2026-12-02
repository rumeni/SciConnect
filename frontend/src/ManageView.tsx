import { useT, type MessageKey } from "./i18n";
import { RemoveRecordForm } from "./Removal";
import type { Catalogs, CreatableKind, PanelEntry } from "./types";

/** What can be created, in the order a new institution is usually filled in. */
const CREATE: { kind: CreatableKind; hint: MessageKey }[] = [
  { kind: "institution", hint: "manage.create.institution.hint" },
  { kind: "instrument", hint: "manage.create.instrument.hint" },
  { kind: "microorganism", hint: "manage.create.microorganism.hint" },
  { kind: "researcher", hint: "manage.create.researcher.hint" },
  { kind: "analysis", hint: "manage.create.analysis.hint" },
];

export function ManageView({
  catalogs,
  onOpen,
  onChanged,
}: {
  catalogs: Catalogs;
  /** Opens a form, or a record, in the side panel. */
  onOpen: (entry: PanelEntry) => void;
  onChanged: () => void;
}) {
  const t = useT();

  return (
    <div className="manage">
      <section>
        <h2>{t("manage.create.title")}</h2>
        <p className="section-hint">{t("manage.create.hint")}</p>
        <div className="create-grid">
          {CREATE.map((item) => (
            <button
              key={item.kind}
              type="button"
              className="create-card"
              onClick={() => onOpen({ create: item.kind })}
            >
              <span className="create-card-plus" aria-hidden="true">
                +
              </span>
              <span className="create-card-title">
                {t(`panel.create.${item.kind}` as MessageKey)}
              </span>
              <span className="create-card-hint">{t(item.hint)}</span>
            </button>
          ))}
        </div>
      </section>

      <section>
        <h2>{t("manage.removing")}</h2>
        <p className="section-hint">{t("manage.removing.hint")}</p>
        <div className="form-stack">
          <RemoveRecordForm catalogs={catalogs} onChanged={onChanged} />
        </div>
      </section>
    </div>
  );
}
