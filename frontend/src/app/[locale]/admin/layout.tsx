import { AppShell } from "@/components/shells";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <AppShell admin>{children}</AppShell>;
}
