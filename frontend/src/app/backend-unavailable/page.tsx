import type { Metadata } from "next";

import { BackendUnavailableView } from "@/components/BackendUnavailableView";

export const metadata: Metadata = {
  title: "Backend Unavailable",
  description:
    "ProofFolio's backend server is temporarily unreachable because free hosting credits have been exhausted.",
  robots: {
    index: false,
    follow: false,
  },
};

export default function BackendUnavailablePage() {
  return <BackendUnavailableView currentPath="/backend-unavailable" />;
}
