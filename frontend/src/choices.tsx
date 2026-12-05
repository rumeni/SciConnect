/**
 * Picking one record out of a long list by typing part of its name.
 *
 * The search filters and every form that chooses a record (an institution, a
 * type, an instrument, an organism, a researcher) use the same matching, so a
 * name is found the same way everywhere.
 */
import { KeyboardEvent, useEffect, useId, useMemo, useRef, useState } from "react";
import { useT } from "./i18n";
import { FieldLabel } from "./form";

/** Lower-cases and strips diacritics, so "sabac" finds "Šabac". */
export function fold(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase();
}

/** A value that can be chosen: a record id, or for the city its name. */
export type Choice = { id: number | string; label: string; selectedLabel?: string };

/** Every option matching the query, ranked: whole-label prefixes first, then word prefixes, then anywhere. */
export function suggest<T extends Choice>(options: T[], query: string): T[] {
  const q = fold(query.trim());
  if (!q) return options;
  const ranked: { item: T; rank: number }[] = [];
  for (const item of options) {
    const label = fold(item.label);
    const at = label.indexOf(q);
    if (at < 0) continue;
    const rank = at === 0 ? 0 : label.split(/[\s,.()\-/]+/).some((w) => w.startsWith(q)) ? 1 : 2;
    ranked.push({ item, rank });
  }
  ranked.sort((a, b) => a.rank - b.rank);
  return ranked.map((r) => r.item);
}

/** The label with the typed part in bold, as in a map search box. */
export function Highlight({ label, query }: { label: string; query: string }) {
  const q = fold(query.trim());
  // fold() keeps one character per character, so indexes line up with the label.
  const folded = fold(label);
  const at = q ? folded.indexOf(q) : -1;
  if (at < 0 || folded.length !== label.length) return <>{label}</>;
  return (
    <>
      {label.slice(0, at)}
      <strong>{label.slice(at, at + q.length)}</strong>
      {label.slice(at + q.length)}
    </>
  );
}

/**
 * A form field that chooses one option: typing narrows the list, and the
 * arrows and Enter pick from it. It stands in for a select whose list can grow
 * too long to scroll through.
 *
 * Only a choice from the list counts. Text that matches nothing is cleared on
 * leaving the field, and a required field left without a choice stops the form
 * from being sent, as a required select would.
 */
export function SearchSelect({
  label,
  value,
  onChange,
  options,
  placeholder,
  required = false,
  disabled = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Choice[];
  placeholder?: string;
  required?: boolean;
  disabled?: boolean;
}) {
  const t = useT();
  const listId = useId();
  const listRef = useRef<HTMLUListElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const selected = options.find((item) => String(item.id) === value);
  const selectedLabel = selected?.selectedLabel ?? selected?.label ?? "";

  const [text, setText] = useState(selectedLabel);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);

  // Keep the field in step with the choice, also when it is made elsewhere
  // (a type just added) or cleared (after a link was saved). A choice cleared
  // by typing into the field is not one of those: the typed text stays.
  useEffect(() => {
    if (value || document.activeElement !== field.current) setText(selectedLabel);
  }, [value, selectedLabel]);

  const matches = useMemo(
    () => suggest(options, text === selectedLabel && value ? "" : text),
    [options, text, selectedLabel, value],
  );

  const empty = options.length === 0;

  // Typed text that was not picked is not a value, and a required field with
  // nothing to pick cannot be filled: either stops the form, with a reason.
  useEffect(() => {
    field.current?.setCustomValidity(
      text && !value
        ? t("choice.pickFromList")
        : required && empty && !value
          ? t("choice.noneToPick")
          : required && !value
            ? t("common.requiredField")
            : "",
    );
  }, [text, value, required, empty, t]);

  useEffect(() => {
    if (!open) return;
    const row = listRef.current?.children[active] as HTMLElement | undefined;
    row?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  const choose = (item: Choice) => {
    setText(item.selectedLabel ?? item.label);
    setOpen(false);
    onChange(String(item.id));
  };

  const type = (next: string) => {
    setText(next);
    setOpen(true);
    setActive(0);
    if (value) onChange("");
  };

  const keyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) setOpen(true);
      else setActive((i) => Math.min(i + 1, matches.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter" && open && matches[active]) {
      // Enter picks; it must not send the form.
      event.preventDefault();
      choose(matches[active]);
    } else if (event.key === "Escape" && open) {
      // Escape closes the list, not the side panel around the form.
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
    }
  };

  const blur = () => {
    setOpen(false);
    if (!value) setText("");
    else setText(selectedLabel);
  };

  const showList = open && !disabled;

  return (
    <label className="combo">
      <FieldLabel label={label} required={required} />
      <div className="combo-field">
        <input
          ref={field}
          type="text"
          role="combobox"
          aria-label={label}
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && matches[active] ? `${listId}-${active}` : undefined}
          autoComplete="off"
          value={text}
          required={required}
          // Not disabled when the list is empty: a disabled field is skipped by
          // the browser's checks, and a required one would let the form through.
          disabled={disabled}
          placeholder={empty ? t("search.noneAvailable") : (placeholder ?? t("choice.typeToSearch"))}
          onChange={(event) => type(event.target.value)}
          onFocus={(event) => {
            setOpen(true);
            setActive(0);
            event.currentTarget.select();
          }}
          onClick={() => setOpen(true)}
          onBlur={blur}
          onKeyDown={keyDown}
        />
        <span className="combo-caret" aria-hidden="true">
          ▾
        </span>
        {showList && (
          <ul className="combo-list" id={listId} role="listbox" ref={listRef}>
            {matches.length === 0 ? (
              <li className="combo-empty">{t("search.noMatches")}</li>
            ) : (
              matches.map((item, index) => (
                <li
                  key={item.id}
                  id={`${listId}-${index}`}
                  role="option"
                  aria-selected={String(item.id) === value}
                  className={index === active ? "active" : undefined}
                  // mousedown, not click: it fires before the input's blur closes the list.
                  onMouseDown={(event) => {
                    event.preventDefault();
                    choose(item);
                  }}
                  onMouseEnter={() => setActive(index)}
                >
                  <span>
                    <Highlight label={item.label} query={text === selectedLabel ? "" : text} />
                  </span>
                </li>
              ))
            )}
          </ul>
        )}
      </div>
    </label>
  );
}
