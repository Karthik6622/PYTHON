import { describe, expect, it } from "vitest";
import { cn, passwordStrength } from "../src/lib/utils";

describe("passwordStrength", () => {
  it("rates weak and strong passwords", () => {
    expect(passwordStrength("abc").score).toBeLessThan(2);
    expect(passwordStrength("Str0ng!Passw0rd#").score).toBe(4);
  });
});

describe("cn", () => {
  it("merges conflicting tailwind classes", () => {
    expect(cn("p-2", "p-4")).toBe("p-4");
  });
});
