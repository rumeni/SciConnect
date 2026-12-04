import { FormEvent, ReactNode, useState } from "react";
import { useT } from "./i18n";

export function Select({
  label,
  value,
  onChange,
  children,
  placeholder,
  required = false,
  disabled = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
  /**
   * Text of the empty option. Left out it reads "Any"; pass null for a select
   * that always has a value.
   */
  placeholder?: string | null;
  required?: boolean;
  disabled?: boolean;
}) {
  const t = useT();
  return (
    <label>
      <span>{label}</span>
      <select
        value={value}
        required={required}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      >
        {placeholder !== null && (
          <option value="">{placeholder ?? t("common.any")}</option>
        )}
        {children}
      </select>
    </label>
  );
}

export function Input({
  label,
  value,
  onChange,
  required = false,
  type = "text",
  placeholder,
  min,
  max,
  step,
  suggestions,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  type?: string;
  placeholder?: string;
  /** For a number field: the smallest value, and the step between values. */
  min?: number;
  max?: number;
  step?: number | "any";
  suggestions?: string[];
}) {
  return (
    <label>
      <span>{label}</span>
      <input
        list={suggestions ? `choices-${label.replace(/\s/g, "-")}` : undefined}
        type={type}
        value={value}
        required={required}
        placeholder={placeholder}
        min={min}
        max={max}
        step={step}
        onChange={(event) => onChange(event.target.value)}
      />
      {suggestions && <datalist id={`choices-${label.replace(/\s/g, "-")}`}>{suggestions.map(value => <option key={value} value={value} />)}</datalist>}
    </label>
  );
}

/**
 * A create/connect form. `onSubmit` resolves to the confirmation message shown
 * on success; a rejection is rendered as an inline error and nothing is reset.
 */
export function CreateForm({
  title,
  hint,
  submitLabel,
  onSubmit,
  onDone,
  children,
  actions,
}: {
  title: string;
  hint?: string;
  submitLabel: string;
  onSubmit: () => Promise<string>;
  onDone: () => void;
  children: ReactNode;
  /** Further buttons shown beside the submit button, such as a cancel. */
  actions?: ReactNode;
}) {
  const t = useT();
  const [status, setStatus] = useState<{ kind: "ok" | "error"; message: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setStatus(null);
    try {
      const message = await onSubmit();
      setStatus({ kind: "ok", message });
      onDone();
    } catch (reason) {
      setStatus({
        kind: "error",
        message: reason instanceof Error ? reason.message : t("common.requestFailed"),
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card-form" onSubmit={submit}>
      <h3>{title}</h3>
      {hint && <p className="form-hint">{hint}</p>}
      <div className="form-grid">{children}</div>
      <div className="form-footer">
        <button className="primary" type="submit" disabled={busy}>
          {busy ? t("common.saving") : submitLabel}
        </button>
        {actions}
        {status && (
          <span className={status.kind === "ok" ? "form-ok" : "form-error"}>
            {status.message}
          </span>
        )}
      </div>
    </form>
  );
}
