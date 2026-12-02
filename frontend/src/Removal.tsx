import { useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { institutionOptionLabel } from "./adminCatalog";
import { Select } from "./form";
import { useT, type MessageKey } from "./i18n";
import type { Catalogs, EntityKind, EntityRef } from "./types";

type Choice = { id: number; label: string };

/** The kinds that can be deleted, in the order the select offers them. */
const KIND_OPTIONS: [EntityKind, MessageKey][] = [
  ["institution", "kind.institution"],
  ["instrument-type", "kind.instrument-type"],
  ["analysis-type", "kind.analysis-type"],
  ["microorganism", "kind.microorganism"],
  ["researcher", "kind.researcher"],
  ["instrument", "manage.instrument.title"],
  ["analysis", "kind.analysis"],
];

/** Delete a record, after saying what will go with it. */
export function RemoveRecordForm({
  catalogs,
  onChanged,
}: {
  catalogs: Catalogs;
  onChanged: () => void;
}) {
  const t = useT();
  const [kind, setKind] = useState<EntityKind | "">("");
  const [id, setId] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [status, setStatus] = useState<{ kind: "ok" | "error"; message: string } | null>(
    null,
  );
  /**
   * The record a refusal was about, not whatever is selected now.
   *
   * The reply arrives after the request, by which time the selection may have
   * moved on. Offering "delete everything it holds" against the current
   * selection would cascade over a record nobody asked about.
   */
  const [cascade, setCascade] = useState<{ ref: EntityRef; label: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const institutionName = (institutionId: number) => {
    const institution = catalogs.institutions.find((entry) => entry.id === institutionId);
    return institution ? institutionOptionLabel(institution, t) : "";
  };

  const choices: Record<EntityKind, Choice[]> = {
    institution: catalogs.institutions.map((item) => ({
      id: item.id,
      label: institutionOptionLabel(item, t),
    })),
    "instrument-type": catalogs.instrumentTypes.map((item) => ({
      id: item.id,
      label: item.name,
    })),
    "analysis-type": catalogs.analysisTypes.map((item) => ({
      id: item.id,
      label: item.name,
    })),
    microorganism: catalogs.microorganisms.map((item) => ({
      id: item.id,
      label: item.scientific_name,
    })),
    researcher: catalogs.researchers.map((item) => ({
      id: item.id,
      label: `${item.full_name} — ${institutionName(item.institution_id)}`,
    })),
    instrument: catalogs.institutionInstruments.map((item) => ({
      id: item.id,
      label: `${
        item.display_name || t("connect.unnamedInstrument", { id: item.id })
      } — ${institutionName(item.institution_id)}`,
    })),
    analysis: catalogs.institutionAnalyses.map((item) => ({
      id: item.id,
      label: `${
        item.public_name || t("connect.unnamedOffering", { id: item.id })
      } — ${institutionName(item.institution_id)}`,
    })),
  };

  const options = kind ? choices[kind] : [];

  const reset = () => {
    setId("");
    setConfirming(false);
    setCascade(null);
  };

  /** Delete one named record. The target is fixed when the request is made. */
  const run = async (target: EntityRef, label: string, withContents: boolean) => {
    setBusy(true);
    setStatus(null);
    try {
      const answer = await api.removeEntity(target, withContents);
      setStatus({ kind: "ok", message: answer.detail });
      reset();
      onChanged();
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : t("delete.failed");
      setStatus({ kind: "error", message });
      const held =
        reason instanceof ApiError &&
        reason.status === 409 &&
        target.kind === "institution";
      setCascade(held ? { ref: target, label } : null);
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  };

  const selected = options.find((item) => String(item.id) === id);
  const target: EntityRef | null = kind && id ? { kind, id: Number(id) } : null;


  return (
    <div className="card-form">
      <h3>{t("delete.title")}</h3>
      <p className="form-hint">{t("delete.hint")}</p>
      <div className="form-grid">
        <Select
          label={t("manage.field.kind")}
          value={kind}
          disabled={busy}
          onChange={(value) => {
            setKind(value as EntityKind | "");
            reset();
            setStatus(null);
          }}
          placeholder={t("manage.pick.kind")}
        >
          {KIND_OPTIONS.map(([value, key]) => (
            <option key={value} value={value}>
              {t(key)}
            </option>
          ))}
        </Select>
        <Select
          label={t("manage.field.record")}
          value={id}
          disabled={busy}
          onChange={(value) => {
            setId(value);
            setConfirming(false);
            setCascade(null);
          }}
          placeholder={kind ? t("manage.pick.record") : t("manage.pick.kindFirst")}
        >
          {options.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </Select>
      </div>

      <div className="form-footer">
        {!confirming ? (
          <button
            type="button"
            className="danger"
            disabled={!target || busy}
            onClick={() => {
              setConfirming(true);
              setStatus(null);
              setCascade(null);
            }}
          >
            {t("common.delete")}
          </button>
        ) : (
          <>
            <button
              type="button"
              className="danger"
              disabled={busy || !target}
              onClick={() => {
                if (target) void run(target, selected?.label ?? "", false);
              }}
            >
              {busy
                ? t("common.deleting")
                : t("delete.confirm", {
                    label: selected?.label ?? t("delete.confirmIt"),
                  })}
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => setConfirming(false)}
            >
              {t("common.cancel")}
            </button>
          </>
        )}

        {cascade && (
          <button
            type="button"
            className="danger"
            disabled={busy}
            onClick={() => void run(cascade.ref, cascade.label, true)}
          >
            {t("delete.cascade", { label: cascade.label })}
          </button>
        )}

        {status && (
          <span className={status.kind === "ok" ? "form-ok" : "form-error"}>
            {status.message}
          </span>
        )}
      </div>
    </div>
  );
}
