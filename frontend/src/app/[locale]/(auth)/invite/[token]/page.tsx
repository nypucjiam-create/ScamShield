import { InvitePage } from "@/components/auth-pages";

export default async function Page({ params }: PageProps<"/[locale]/invite/[token]">) {
  const { token } = await params;
  return <InvitePage token={token} />;
}
