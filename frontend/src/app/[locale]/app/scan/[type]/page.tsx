import { notFound } from "next/navigation";
import { ScanPage } from "@/components/app-pages";
import { SCAN_TYPES, type ScanType } from "@/lib/api";

export const dynamicParams = true;

export default async function Page({ params }: PageProps<"/[locale]/app/scan/[type]">) {
  const { type } = await params;
  if (!(SCAN_TYPES as readonly string[]).includes(type)) notFound();
  return <ScanPage key={type} type={type as ScanType} />;
}
