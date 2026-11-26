import { ScanDetailPage } from "@/components/app-pages";

export const dynamicParams = true;

export default async function Page({ params }: PageProps<"/[locale]/app/scans/[id]">) {
  const { id } = await params;
  return <ScanDetailPage id={id} />;
}
