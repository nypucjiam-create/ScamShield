import { Suspense } from "react";
import { RegisterPage } from "@/components/auth-pages";

export default function Page() {
  return (
    <Suspense>
      <RegisterPage />
    </Suspense>
  );
}
