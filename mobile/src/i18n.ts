export interface LanguageOption {
  code: string;
  name: string;
  native: string;
  rtl: boolean;
}

export const SUPPORTED_LANGUAGES: LanguageOption[] = [
  { code: "en", name: "English", native: "English", rtl: false },
  { code: "ar", name: "Arabic", native: "العربية", rtl: true },
  { code: "fr", name: "French", native: "Français", rtl: false },
  { code: "es", name: "Spanish", native: "Español", rtl: false },
  { code: "de", name: "German", native: "Deutsch", rtl: false },
  { code: "pt", name: "Portuguese", native: "Português", rtl: false },
  { code: "pt-BR", name: "Portuguese (Brazil)", native: "Português (Brasil)", rtl: false },
  { code: "tr", name: "Turkish", native: "Türkçe", rtl: false },
  { code: "it", name: "Italian", native: "Italiano", rtl: false },
  { code: "nl", name: "Dutch", native: "Nederlands", rtl: false },
  { code: "ru", name: "Russian", native: "Русский", rtl: false },
  { code: "zh", name: "Chinese (Simplified)", native: "简体中文", rtl: false },
  { code: "zh-TW", name: "Chinese (Traditional)", native: "繁體中文", rtl: false },
  { code: "hi", name: "Hindi", native: "हिन्दी", rtl: false },
  { code: "id", name: "Indonesian", native: "Bahasa Indonesia", rtl: false },
  { code: "ko", name: "Korean", native: "한국어", rtl: false },
  { code: "pl", name: "Polish", native: "Polski", rtl: false },
  { code: "fa", name: "Persian", native: "فارسی", rtl: true },
  { code: "uk", name: "Ukrainian", native: "Українська", rtl: false },
  { code: "vi", name: "Vietnamese", native: "Tiếng Việt", rtl: false },
  { code: "th", name: "Thai", native: "ไทย", rtl: false },
  { code: "sv", name: "Swedish", native: "Svenska", rtl: false },
  { code: "nb", name: "Norwegian Bokmål", native: "Norsk bokmål", rtl: false },
  { code: "da", name: "Danish", native: "Dansk", rtl: false },
  { code: "fi", name: "Finnish", native: "Suomi", rtl: false },
  { code: "cs", name: "Czech", native: "Čeština", rtl: false },
  { code: "hu", name: "Hungarian", native: "Magyar", rtl: false },
  { code: "ro", name: "Romanian", native: "Română", rtl: false },
  { code: "bg", name: "Bulgarian", native: "Български", rtl: false },
  { code: "hr", name: "Croatian", native: "Hrvatski", rtl: false },
  { code: "bs", name: "Bosnian", native: "Bosanski", rtl: false },
  { code: "sl", name: "Slovenian", native: "Slovenščina", rtl: false },
  { code: "sr", name: "Serbian", native: "Српски", rtl: false },
  { code: "sr-CS", name: "Serbian (Latin)", native: "Srpski (Latin)", rtl: false },
  { code: "af", name: "Afrikaans", native: "Afrikaans", rtl: false },
  { code: "ta", name: "Tamil", native: "தமிழ்", rtl: false },
  { code: "km", name: "Khmer", native: "ភាសាខ្មែរ", rtl: false },
  { code: "my", name: "Burmese", native: "မြန်မာဘာသာ", rtl: false },
  { code: "mn", name: "Mongolian", native: "Монгол", rtl: false },
  { code: "uz", name: "Uzbek", native: "Oʻzbek", rtl: false },
  { code: "eo", name: "Esperanto", native: "Esperanto", rtl: false },
];

export const STRINGS: Record<string, Record<string, string>> = {
  en: {
    appTitle: "Sahaab Field Studio",
    overview: "Overview",
    surveys: "Site Surveys",
    installations: "Installations",
    snags: "Snags",
    settings: "Language",
    workspaceUrl: "Workspace URL",
    connect: "Connect Workspace",
    floorHeight: "Floor-to-Floor (mm)",
    openSnags: "Open Site Snags",
    upcomingInstalls: "Upcoming Installations",
  },
  ar: {
    appTitle: "سحاب — تطبيق المواقع الميداني",
    overview: "نظرة عامة",
    surveys: "معاينات الموقع",
    installations: "التركيبات",
    snags: "الملاحظات",
    settings: "اللغة",
    workspaceUrl: "رابط مساحة العمل",
    connect: "اتصال بمساحة العمل",
    floorHeight: "ارتفاع الدور (مم)",
    openSnags: "ملاحظات الموقع المفتوحة",
    upcomingInstalls: "التركيبات القادمة",
  },
  fr: {
    appTitle: "Sahaab Atelier Terrain",
    overview: "Aperçu",
    surveys: "Relevés",
    installations: "Installations",
    snags: "Réserves",
    settings: "Langue",
    workspaceUrl: "URL de l'espace",
    connect: "Connecter",
    floorHeight: "Hauteur sous dalle (mm)",
    openSnags: "Réserves ouvertes",
    upcomingInstalls: "Installations prévues",
  },
};

export function isRtl(code: string): boolean {
  return SUPPORTED_LANGUAGES.some((l) => l.code === code && l.rtl);
}

export function t(lang: string, key: string): string {
  return (STRINGS[lang] && STRINGS[lang][key]) || STRINGS.en[key] || key;
}
