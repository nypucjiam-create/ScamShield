import { MarketingShell } from "@/components/shells";

export default function MarketingLayout({ children }: LayoutProps<"/[locale]">) {
  return <MarketingShell>{children}</MarketingShell>;
}
