import { EntityWizard } from "./EntityWizard";
import { useT } from "./i18n";
import { RemoveRecordForm } from "./Removal";
import type { Catalogs } from "./types";

export function ManageView({
  catalogs,
  onChanged,
}: {
  catalogs: Catalogs;
  onChanged: () => void;
}) {
  const t = useT();

  return (
    <div className="manage">
      <section>
        <h2>{t("wizard.title")}</h2>
        <p className="section-hint">{t("wizard.hint")}</p>
        <EntityWizard catalogs={catalogs} onChanged={onChanged} />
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
