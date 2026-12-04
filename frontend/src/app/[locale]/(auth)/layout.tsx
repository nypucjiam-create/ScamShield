import { Montserrat } from "next/font/google";
import "@/components/auth.css";

const montserrat = Montserrat({ subsets: ["latin", "latin-ext", "cyrillic", "cyrillic-ext"], variable: "--font-montserrat", display: "swap" });

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return <div className={montserrat.variable}>{children}</div>;
}
