import { Suspense } from "react";
import { AuthSlider } from "@/components/auth-slider";

/** One card for both routes: it stays mounted while the address changes between /login and /register. */
export default function DoorLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <Suspense>
        <AuthSlider />
      </Suspense>
      {children}
    </>
  );
}
