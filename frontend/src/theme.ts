// Şiddet (severity) → renk/etiket eşlemesi (tüm sayfalarda ortak)
export const SEVERITY_META: Record<
  string,
  { label: string; color: "error" | "warning" | "info" | "success" | "default" }
> = {
  reject: { label: "Reddet", color: "error" },
  warn: { label: "Uyar", color: "warning" },
  fixable: { label: "Düzeltilebilir", color: "info" },
  info: { label: "Bilgi", color: "default" },
};

export const STATUS_META: Record<
  string,
  { label: string; color: "error" | "warning" | "info" | "success" | "default" }
> = {
  clean: { label: "Temiz", color: "success" },
  fixed: { label: "Düzeltildi", color: "success" },
  suspect: { label: "Şüpheli", color: "warning" },
  rejected: { label: "Reddedildi", color: "error" },
};

export const SHIFT_LABEL: Record<number, string> = {
  1: "1 · Sabah",
  2: "2 · Öğle",
  3: "3 · Gece",
};
