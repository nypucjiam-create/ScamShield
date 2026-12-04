import { CheckoutPage } from "@/components/checkout";

export const dynamicParams = true;

export default async function Page({ params }: PageProps<"/[locale]/app/billing/checkout/[session]">) {
  const { session } = await params;
  return <CheckoutPage key={session} sessionId={session} />;
}
