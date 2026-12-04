import { expect, test } from "@playwright/test";
import type { Indicator } from "../src/lib/api";
import { annotate } from "../src/lib/highlight";

const ind = (code: string, evidence: unknown, contribution = 20, kind: "risk" | "mitigation" = "risk") =>
  ({ code, category: "test", kind, title: code, source: "rule", evidence, contribution }) as unknown as Indicator;
const marks = (text: string, list: Indicator[]) =>
  annotate(text, list)
    .segments.filter((s) => s.mark)
    .map((s) => s.text);

test.describe("annotate", () => {
  test("keeps the text intact and the original case", () => {
    const text = "Kaspi: Сообщите КОД из SMS";
    const a = annotate(text, [ind("otp", { match: "сообщите код" })]);
    expect(a.segments.map((s) => s.text).join("")).toBe(text);
    expect(marks(text, [ind("otp", { match: "сообщите код" })])).toEqual(["Сообщите КОД"]);
  });

  test("numbers follow reading order, not weight", () => {
    const a = annotate("one first then second", [ind("b", { match: "second" }, 40), ind("a", { match: "first" }, 5)]);
    expect(a.numbers.get(1)).toBe(1);
    expect(a.numbers.get(0)).toBe(2);
    expect(a.segments.filter((s) => s.mark).map((s) => s.mark!.tone)).toEqual(["caution", "danger"]);
  });

  test("treats ё and е as the same letter", () => {
    expect(marks("Переведём деньги", [ind("x", { match: "переведем" })])).toEqual(["Переведём"]);
  });

  test("keeps offsets when lower case changes length", () => {
    expect(marks("İİ перевод", [ind("x", { match: "перевод" })])).toEqual(["перевод"]);
  });

  test("the heavier indicator wins an overlap", () => {
    const a = annotate("send the code now", [ind("light", { match: "the code" }, 5), ind("heavy", { match: "code now" }, 30)]);
    expect(a.segments.filter((s) => s.mark).map((s) => s.text)).toEqual(["code now"]);
    expect(a.numbers.has(0)).toBe(false);
  });

  test("ignores masked placeholders, short fragments, mitigations and missing text", () => {
    const list = [
      ind("a", { match: "перейдите urltoken" }),
      ind("b", { match: "на" }),
      ind("c", { match: "карта" }, 0, "mitigation"),
      ind("d", { match: "нет такого" }),
      ind("e", null),
      ind("f", ["карта"]),
    ];
    expect(marks("на карта urltoken", list)).toEqual([]);
  });

  test("host evidence is marked only inside a host name", () => {
    expect(marks("top kaspi http://kaspi-bank.top/verify", [ind("tld", { tld: "top" })])).toEqual([".top"]);
    expect(marks("kaspi-bank is a label, site https://kaspi-bank.top", [ind("brand", { label: "kaspi-bank" })])).toEqual(["kaspi-bank"]);
    expect(annotate("kaspi then kaspi.top", [ind("brand", { label: "kaspi" })]).segments[0].text).toBe("kaspi then ");
  });

  test("falls back to the next fragment when the first spot is taken", () => {
    const list = [ind("brand", { label: "kaspi-bonus" }, 40), ind("tld", { tld: "top" }, 10), ind("kw", { keywords: ["bonus", "login"] }, 12)];
    expect(marks("http://kaspi-bonus.top/login", list)).toEqual(["kaspi-bonus", ".top", "login"]);
  });

  test("a stem match is widened to whole words", () => {
    expect(marks("Это служба безопасности банка. Карта списана", [ind("a", { match: "служба безопасности банк" }), ind("b", { match: "списан" })])).toEqual([
      "служба безопасности банка",
      "списана",
    ]);
    expect(marks("Код карты: 1234", [ind("a", { match: "код карты:" })])).toEqual(["Код карты:"]);
  });

  test("empty text and markup stay plain text", () => {
    expect(annotate("", [ind("a", { match: "x" })]).segments).toEqual([]);
    expect(annotate("<b>код</b>", [ind("a", { match: "код" })]).segments.map((s) => s.text)).toEqual(["<b>", "код", "</b>"]);
  });
});
