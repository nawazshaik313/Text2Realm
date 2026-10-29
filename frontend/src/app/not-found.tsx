import { EmptyState, GlassButton } from "@/components/ui";

export default function NotFound() {
  return (
    <main id="main" className="mx-auto w-full max-w-xl px-4 py-20">
      <EmptyState
        title="Page not found"
        description="The link may be old, or the video was deleted."
        action={<GlassButton href="/library">Go to your library</GlassButton>}
      />
    </main>
  );
}
