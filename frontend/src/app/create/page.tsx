import type { Metadata } from "next";

import { RequireAuth } from "@/lib/auth";

import { CreateForm } from "./form";

export const metadata: Metadata = { title: "Create a video" };

export default function CreatePage() {
  return (
    <RequireAuth>
      <CreateForm />
    </RequireAuth>
  );
}
