import Link from "next/link";
import { LogoMark } from "./Logo";
import { ThemeToggle } from "./theme";

/** The bar above text pages: logo back to the map, the section's name, the theme switch. */
export function PageHeader({ section, href }: { section: string; href: string }) {
  return (
    <header className="border-b border-line">
      <div className="mx-auto flex max-w-3xl items-center gap-3 px-5 py-3">
        <Link href="/" className="flex items-center gap-2.5" aria-label="MeghDristi, back to the map">
          <LogoMark size={30} idPrefix="pg" />
          <span className="text-[16px] font-semibold tracking-tight text-ink">MeghDristi</span>
        </Link>
        <Link href={href} className="ml-1 whitespace-nowrap text-sm text-muted hover:text-ink">
          / {section}
        </Link>
        <div className="ml-auto flex items-center gap-1">
          <Link href="/" className="whitespace-nowrap rounded-full px-3 py-1.5 text-sm font-medium text-accent hover:underline">
            <span className="max-sm:hidden">Open the </span>
            <span className="max-sm:capitalize">map</span> →
          </Link>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
