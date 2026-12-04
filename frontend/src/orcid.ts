export const orcidHref = (value: string | null, email?: string | null) => {
  const id = value?.trim().match(/^(?:(?:https?:\/\/)?(?:www\.)?orcid\.org\/)?([0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X])\/?$/i)?.[1]?.toUpperCase();
  if (!id) return undefined;
  // Historical seed profiles used reserved example.org emails and synthetic IDs.
  if (email?.toLowerCase().endsWith("@example.org") && /^0000-0002-00(?:0[1-9]|1[0-9]|2[0-2])-0000$/.test(id)) return undefined;
  const digits = id.replaceAll("-", "");
  let total = 0;
  for (const digit of digits.slice(0, -1)) total = (total + Number(digit)) * 2;
  const check = (12 - total % 11) % 11;
  return digits.at(-1) === (check === 10 ? "X" : String(check)) ? "https://orcid.org/" + id : undefined;
};
