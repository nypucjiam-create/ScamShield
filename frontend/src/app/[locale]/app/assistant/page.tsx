import { Suspense } from "react";
import { AssistantPage } from "@/components/app-pages";

export default function Page() {
  return (
    <Suspense>
      <AssistantPage />
    </Suspense>
  );
}
