# Редизайн «Разбор»: план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Исполняется в этой же сессии, без коммитов (владелец не просил).

**Goal:** заменить вид сайта целиком: человек видит, в каком месте текста его обманывают и что делать.

**Architecture:** имена токенов и API компонентов сохраняются, меняются значения и разметка. Подсветка — чистая функция без React, экран результата её только рисует.

**Tech Stack:** Next.js 16.4, React 19, Tailwind 4, lucide-react, Playwright.

**Spec:** [2026-11-30-razbor-redesign-design.md](../specs/2026-11-30-razbor-redesign-design.md)

## Global Constraints
- Бэкенд, API, тарифы и тексты правил не менять.
- Низкий риск — серо-синий, нигде нет «безопасно»; «не гарантия» внутри вердикта.
- KK/RU/EN, светлая и тёмная тема, 360–1440 px, WCAG AA; фокус виден, цели ≥ 44 px на телефоне.
- CSP `default-src 'self'`; текст пользователя выводится как текст React, подозрительные адреса не ссылки.
- Введённый текст не отправляется и не сохраняется сверх самой проверки.
- Подписи полей, `role="meter"` и имена кнопок, на которых стоят e2e, сохраняются.

## Review Focus
- Фрагмент не из текста (сайт, письмо): признак в списке без метки.
- `urltoken` и обезличенные значения: не показываются пользователю.
- Нет признаков: «Признаков не найдено» и что не проверено, а не «всё хорошо».
- Длинный адрес без пробелов на 360 px: переносится, страница не едет вбок.
- Смена языка или темы на результате: разметка и контраст держатся.

### Task 1: Токены и базовые компоненты
**Files:** `globals.css`, `[locale]/layout.tsx`, `components/ui.tsx`, `[locale]/error.tsx` (новый), `[locale]/not-found.tsx`
- [ ] Значения токенов из таблиц дизайна; добавить `--field`, `--mark-*`, `--risk-ink`; шрифт Golos Text; тема: сохранённая → системная → светлая.
- [ ] `Field` связывает подсказку и ошибку через `aria-describedby`.
- [ ] `npm run typecheck` без ошибок.

### Task 2: Подсветка и результат
**Files:** создать `lib/highlight.ts`, `components/annotated.tsx`, `e2e/highlight.spec.ts`; изменить `verdict.tsx`, `scan-result.tsx`, `scan-forms.tsx`
**Produces:** `annotate(text: string, indicators: Indicator[]): Annotation`, где `Annotation = { segments: Segment[]; numbers: Map<number, number> }`, `Segment = { text: string; mark?: { n: number; index: number; tone: "danger" | "caution" } }`; `evidenceFragments(ind): { value: string; hostOnly: boolean; minLen: number }[]`.
- [ ] Тест: регистр, «ё», казахские буквы, наложение, не найдено, токены, `host` только в имени хоста, короткие фрагменты, порог 15. Сначала падает.
- [ ] Реализация, тест проходит.
- [ ] Вердикт во всю ширину, текст с метками, строки признаков, «Что делать» сразу после вердикта на телефоне.

### Task 3: Главная и публичные страницы
**Files:** `marketing.tsx`, `shells.tsx`, `messages/{en,ru,kk}.ts`
- [ ] Главная, проверки, тарифы таблицей, помощь, документы. `public.spec.ts` проходит.

### Task 4: Вход и кабинет
**Files:** `auth-pages.tsx`, `app-pages.tsx`, `charts.tsx`
- [ ] Вход без карточки; обзор начинается с поля проверки; история строками на телефоне. `journey.spec.ts` проходит.

### Task 5: Команда и админка
**Files:** `workspace-pages.tsx`
- [ ] Тарифы админки строками, значок вместо «✓», остальное через общие компоненты.

### Task 6: Проверка
- [ ] `lint`, `typecheck`, `build`; e2e; axe в обеих темах; снимки 360/768/1440; нет горизонтальной прокрутки.
