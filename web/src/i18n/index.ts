import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import { enUS } from "./en-US";
import { ptBR } from "./pt-BR";

export const LOCALES = ["pt-BR", "en-US"] as const;
export type Locale = (typeof LOCALES)[number];
const STORAGE_KEY = "acp.locale";

function initialLocale(): Locale {
  const saved = typeof localStorage !== "undefined" ? localStorage.getItem(STORAGE_KEY) : null;
  if (saved && (LOCALES as readonly string[]).includes(saved)) return saved as Locale;
  return typeof navigator !== "undefined" && navigator.language.startsWith("en") ? "en-US" : "pt-BR";
}

void i18n.use(initReactI18next).init({
  resources: { "pt-BR": { translation: ptBR }, "en-US": { translation: enUS } },
  lng: initialLocale(),
  fallbackLng: "pt-BR",
  interpolation: { escapeValue: false },
});

i18n.on("languageChanged", (lng) => {
  document.documentElement.lang = lng;
  localStorage.setItem(STORAGE_KEY, lng);
});
document.documentElement.lang = i18n.language;

export default i18n;
