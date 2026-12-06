import { FormEvent, ReactNode, useEffect, useId, useRef, useState } from "react";
import { useT } from "./i18n";

/** The asterisk is visual; native required semantics are exposed by the input. */
export function FieldLabel({label, required}: {label: string; required: boolean}) {
  return <span>{label}{required && <span aria-hidden="true" style={{color: "#d32f2f"}}> *</span>}</span>;
}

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
  const field = useRef<HTMLSelectElement>(null);
  useEffect(() => {
    field.current?.setCustomValidity(required && !value.trim() ? t("common.requiredField") : "");
  }, [required, value, t]);
  return (
    <label>
      <FieldLabel label={label} required={required} />
      <select
        ref={field}
        aria-label={label}
        value={value}
        required={required}
        disabled={disabled}
        onInvalid={(event) => {
          if (required && !event.currentTarget.value.trim()) event.currentTarget.setCustomValidity(t("common.requiredField"));
        }}
        onChange={(event) => {
          event.currentTarget.setCustomValidity("");
          onChange(event.target.value);
        }}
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
  const listId = useId();
  const t = useT();
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => {
    field.current?.setCustomValidity(required && !value.trim() ? t("common.requiredField") : "");
  }, [required, value, t]);
  return (
    <label>
      <FieldLabel label={label} required={required} />
      <input
        ref={field}
        aria-label={label}
        list={suggestions ? listId : undefined}
        type={type}
        value={value}
        required={required}
        placeholder={placeholder}
        min={min}
        max={max}
        step={step}
        onInvalid={(event) => {
          if (required && !event.currentTarget.value.trim()) event.currentTarget.setCustomValidity(t("common.requiredField"));
        }}
        onChange={(event) => {
          event.currentTarget.setCustomValidity("");
          onChange(event.target.value);
        }}
      />
      {suggestions && <datalist id={listId}>{suggestions.map(value => <option key={value} value={value} />)}</datalist>}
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
  showSuccess = true,
  disabled = false,
}: {
  title: string;
  hint?: string;
  submitLabel: string;
  onSubmit: () => Promise<string>;
  onDone: () => void;
  children: ReactNode;
  /** Further buttons shown beside the submit button, such as a cancel. */
  actions?: ReactNode;
  showSuccess?: boolean;
  disabled?: boolean;
}) {
  const t = useT();
  const [status, setStatus] = useState<{ kind: "ok" | "error"; message: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || disabled) return;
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
        <button className="primary" type="submit" disabled={busy || disabled}>
          {busy ? t("common.saving") : submitLabel}
        </button>
        {actions}
        {showSuccess && <span role="status" className="form-ok">{status?.kind === "ok" ? status.message : ""}</span>}
        <span role="alert" className="form-error">{status?.kind === "error" ? status.message : ""}</span>
      </div>
    </form>
  );
}
