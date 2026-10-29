import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSpinner, RequireAuth } from "@/lib/auth";

import { VideoView } from "./view";

export const metadata: Metadata = { title: "Video" };

export default function VideoPage() {
  return (
    // the id is only known per request: everything that reads the URL sits inside Suspense
    <Suspense fallback={<PageSpinner />}>
      <RequireAuth>
        <VideoView />
      </RequireAuth>
    </Suspense>
  );
}
