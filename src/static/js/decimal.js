// Форматирование десятичных строк API без потери цифр при преобразовании в Number.
export function formatDecimal(value, minimumFractionDigits = 0) {
  const match = String(value).match(/^([+-]?)(\d+)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/);
  if (!match) return "—";
  const digits = match[2] + (match[3] ?? "");
  const point = match[2].length + Number(match[4] ?? 0);
  let whole = point <= 0 ? "0" : digits.slice(0, point).padEnd(point, "0");
  let fraction = point <= 0 ? "0".repeat(-point) + digits : digits.slice(point);
  whole = whole.replace(/^0+(?=\d)/, "");
  fraction = fraction.replace(/0+$/, "").padEnd(minimumFractionDigits, "0");
  const sign = match[1] === "-" && /[1-9]/.test(digits) ? "−" : "";
  return sign + whole.replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0") + (fraction ? `,${fraction}` : "");
}

export function formatBomMoney(value) {
  return `${formatDecimal(value, 2)} ₽`;
}

export function positiveDecimal(value) {
  const normalized = String(value).trim().replace(",", ".");
  if (!/^\d{1,12}(?:\.\d{1,6})?$/.test(normalized) || !/[1-9]/.test(normalized)) {
    throw new Error("Укажите положительное количество: до 12 цифр и 6 знаков после запятой.");
  }
  return normalized;
}
