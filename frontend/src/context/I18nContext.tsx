import React, { createContext, useContext, useEffect, useState } from 'react';
import { Locale, translations } from '../i18n/translations';

interface I18nContextValue {
  locale: Locale;
  dir: 'ltr' | 'rtl';
  t: (typeof translations)[Locale];
  toggleLocale: () => void;
  setLocale: (loc: Locale) => void;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export const I18nProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [locale, setLocaleState] = useState<Locale>(() => {
    const saved = localStorage.getItem('paylink_locale');
    return saved === 'ar' ? 'ar' : 'en';
  });

  const dir = locale === 'ar' ? 'rtl' : 'ltr';

  useEffect(() => {
    localStorage.setItem('paylink_locale', locale);
    document.documentElement.lang = locale;
    document.documentElement.dir = dir;
  }, [locale, dir]);

  const setLocale = (loc: Locale) => setLocaleState(loc);
  const toggleLocale = () => setLocaleState((prev) => (prev === 'en' ? 'ar' : 'en'));

  return (
    <I18nContext.Provider
      value={{
        locale,
        dir,
        t: translations[locale],
        toggleLocale,
        setLocale,
      }}
    >
      {children}
    </I18nContext.Provider>
  );
};

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error('useI18n must be used inside I18nProvider');
  return ctx;
}
