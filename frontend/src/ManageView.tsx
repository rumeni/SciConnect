import { useT, type MessageKey } from "./i18n";
import type { CreatableKind, PanelEntry } from "./types";

/** What can be created, in the order a new institution is usually filled in. */
const CREATE: { kind: CreatableKind; hint: MessageKey }[] = [
  { kind: "institution", hint: "manage.create.institution.hint" },
  { kind: "instrument", hint: "manage.create.instrument.hint" },
  { kind: "analysis", hint: "manage.create.analysis.hint" },
  { kind: "microorganism", hint: "manage.create.microorganism.hint" },
  { kind: "researcher", hint: "manage.create.researcher.hint" },
];

/**
 * Where records are created. Changing and deleting one happen on the record
 * itself, in the side panel, so every action on a record is in one place.
 */
export function ManageView({
  onOpen,
}: {
  /** Opens a form, or a record, in the side panel. */
  onOpen: (entry: PanelEntry) => void;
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
    </div>
  );
}
