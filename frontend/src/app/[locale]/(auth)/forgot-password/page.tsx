import { Suspense } from "react";
import { ForgotPage } from "@/components/auth-pages";

export default function Page() {
  return (
    <Suspense>
      <ForgotPage />
    </Suspense>
  );
}
