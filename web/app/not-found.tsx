import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";

export default function NotFound() {
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <SiteHeader />
      <main className="mx-auto max-w-4xl px-4 py-16 sm:px-6">
        <p className="text-sm text-muted">404</p>
        <h1 className="mt-1 font-serif text-[34px] font-semibold leading-tight tracking-tight">There is no page here</h1>
        <p className="mt-3 text-muted">The address may be mistyped, or the page may have moved.</p>
        <p className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm font-semibold">
          <Link href="/" className="text-link hover:underline">
            Open the map →
          </Link>
          <Link href="/district" className="text-link hover:underline">
            All districts →
          </Link>
        </p>
      </main>
    </div>
  );
}
