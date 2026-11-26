import { Suspense } from "react";
import { ResetPage } from "@/components/auth-pages";

export default function Page() {
  return (
    <Suspense>
      <ResetPage />
    </Suspense>
  );
}
