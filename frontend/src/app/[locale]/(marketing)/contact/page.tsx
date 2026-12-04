import { Suspense } from "react";
import { ContactPage } from "@/components/marketing";

export default function Page() {
  return (
    <Suspense>
      <ContactPage />
    </Suspense>
  );
}
